#!/bin/bash

# Trading Journal Pro - Deployment Script
# Cloud-native microservices deployment automation

set -euo pipefail

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
ENVIRONMENT="${1:-development}"
NAMESPACE="trading-journal-${ENVIRONMENT}"
HELM_CHART="$PROJECT_ROOT/helm/trading-journal"
VALUES_FILE="$PROJECT_ROOT/helm/trading-journal/values.${ENVIRONMENT}.yaml"

# Logging functions
log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

log_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check prerequisites
check_prerequisites() {
    log_info "Checking prerequisites..."
    
    # Check kubectl
    if ! command -v kubectl &> /dev/null; then
        log_error "kubectl is not installed"
        exit 1
    fi
    
    # Check helm
    if ! command -v helm &> /dev/null; then
        log_error "helm is not installed"
        exit 1
    fi
    
    # Check docker
    if ! command -v docker &> /dev/null; then
        log_error "docker is not installed"
        exit 1
    fi
    
    # Check kubernetes connection
    if ! kubectl cluster-info &> /dev/null; then
        log_error "Cannot connect to Kubernetes cluster"
        exit 1
    fi
    
    # Check if namespace exists
    if ! kubectl get namespace "$NAMESPACE" &> /dev/null; then
        log_warning "Namespace $NAMESPACE does not exist. Creating it..."
        kubectl create namespace "$NAMESPACE"
    fi
    
    log_success "Prerequisites check passed"
}

# Build and push Docker images
build_images() {
    log_info "Building Docker images..."
    
    local services=("user-service" "trading-service" "portfolio-service" "analytics-service" "risk-service" "frontend" "api-gateway")
    local registry="trading-journal-${ENVIRONMENT}"
    local version=$(git rev-parse --short HEAD 2>/dev/null || echo "latest")
    
    for service in "${services[@]}"; do
        log_info "Building $service..."
        
        local service_dir="$PROJECT_ROOT/services/$service"
        local image_name="$registry/$service:$version"
        
        if [[ -d "$service_dir" ]]; then
            cd "$service_dir"
            
            # Build multi-stage Docker image
            docker build -t "$image_name" .
            
            # Tag as latest for development
            if [[ "$ENVIRONMENT" == "development" ]]; then
                docker tag "$image_name" "$registry/$service:latest"
            fi
            
            # Push to registry
            log_info "Pushing $service..."
            docker push "$image_name"
            
            if [[ "$ENVIRONMENT" == "development" ]]; then
                docker push "$registry/$service:latest"
            fi
            
            cd "$PROJECT_ROOT"
        else
            log_warning "Service directory $service_dir not found, skipping..."
        fi
    done
    
    log_success "Docker images built and pushed"
}

# Deploy infrastructure
deploy_infrastructure() {
    log_info "Deploying infrastructure components..."
    
    # Deploy database
    log_info "Deploying PostgreSQL cluster..."
    kubectl apply -f "$PROJECT_ROOT/infrastructure/database/" --namespace="$NAMESPACE"
    
    # Wait for database to be ready
    log_info "Waiting for database to be ready..."
    kubectl wait --for=condition=ready pod -l app=postgresql --namespace="$NAMESPACE" --timeout=300s
    
    # Deploy Redis
    log_info "Deploying Redis cluster..."
    helm repo add bitnami https://charts.bitnami.com/bitnami
    helm upgrade --install redis bitnami/redis \
        --namespace="$NAMESPACE" \
        --set auth.password="redis-password-change-me" \
        --set master.persistence.size="20Gi" \
        --set replica.replicaCount=2 \
        --set replica.persistence.size="20Gi" \
        --values="$PROJECT_ROOT/helm/trading-journal/values.${ENVIRONMENT}.yaml"
    
    # Deploy Kafka
    log_info "Deploying Kafka cluster..."
    helm upgrade --install kafka bitnami/kafka \
        --namespace="$NAMESPACE" \
        --set replicaCount=3 \
        --set persistence.size="50Gi" \
        --set zookeeper.persistence.size="10Gi" \
        --values="$PROJECT_ROOT/helm/trading-journal/values.${ENVIRONMENT}.yaml"
    
    log_success "Infrastructure deployed"
}

# Deploy monitoring
deploy_monitoring() {
    log_info "Deploying monitoring stack..."
    
    # Create monitoring namespace
    if ! kubectl get namespace monitoring &> /dev/null; then
        kubectl create namespace monitoring
    fi
    
    # Deploy Prometheus
    kubectl apply -f "$PROJECT_ROOT/infrastructure/monitoring/" --namespace=monitoring
    
    # Deploy Grafana
    helm repo add grafana https://grafana.github.io/helm-charts
    helm upgrade --install grafana grafana/grafana \
        --namespace=monitoring \
        --set persistence.enabled=true \
        --set persistence.size="10Gi" \
        --set adminPassword="admin-change-me"
    
    # Deploy Jaeger
    helm repo add jaegertracing https://jaegertracing.github.io/helm-charts
    helm upgrade --install jaeger jaegertracing/jaeger \
        --namespace=monitoring \
        --set provisionDataStore.cassandra=false \
        --set storage.type=elasticsearch \
        --set elasticsearch.enabled=true \
        --set elasticsearch.master.replicaCount=3 \
        --set elasticsearch.data.replicaCount=3
    
    log_success "Monitoring stack deployed"
}

# Deploy application services
deploy_services() {
    log_info "Deploying application services..."
    
    # Update Helm dependencies
    helm dependency update "$HELM_CHART"
    
    # Deploy with Helm
    helm upgrade --install trading-journal "$HELM_CHART" \
        --namespace="$NAMESPACE" \
        --values="$VALUES_FILE" \
        --set global.imageRegistry="trading-journal-${ENVIRONMENT}" \
        --set global.environment="$ENVIRONMENT" \
        --timeout=10m \
        --wait
    
    log_success "Application services deployed"
}

# Deploy API Gateway
deploy_api_gateway() {
    log_info "Deploying API Gateway..."
    
    # Install Kong if not already installed
    if ! helm repo list | grep -q kong; then
        helm repo add kong https://charts.konghq.com
        helm repo update
    fi
    
    # Deploy Kong
    helm upgrade --install kong kong/kong \
        --namespace="$NAMESPACE" \
        --set ingressController.enabled=true \
        --set ingressController.installCRDs=true \
        --set admin.enabled=true \
        --set admin.type=ClusterIP \
        --set postgresql.enabled=false \
        --set env.database=off \
        --values="$PROJECT_ROOT/helm/trading-journal/values.${ENVIRONMENT}.yaml"
    
    # Apply Kong configuration
    kubectl apply -f "$PROJECT_ROOT/services/api-gateway/" --namespace="$NAMESPACE"
    
    log_success "API Gateway deployed"
}

# Run health checks
health_check() {
    log_info "Running health checks..."
    
    local services=("user-service" "trading-service" "portfolio-service" "analytics-service" "risk-service")
    local max_attempts=30
    local attempt=1
    
    while [[ $attempt -le $max_attempts ]]; do
        log_info "Health check attempt $attempt/$max_attempts"
        
        local all_healthy=true
        
        for service in "${services[@]}"; do
            local health_url="http://$service.$NAMESPACE.svc.cluster.local:8001/health"
            
            if kubectl run health-check-$service --rm -i --restart=Never \
                --image=curlimages/curl -- curl -f -s "$health_url" &> /dev/null; then
                log_success "$service is healthy"
            else
                log_warning "$service is not ready yet"
                all_healthy=false
            fi
        done
        
        if [[ "$all_healthy" == true ]]; then
            log_success "All services are healthy"
            return 0
        fi
        
        sleep 10
        ((attempt++))
    done
    
    log_error "Health check failed after $max_attempts attempts"
    return 1
}

# Run smoke tests
smoke_tests() {
    log_info "Running smoke tests..."
    
    # Test API Gateway
    local api_gateway_url="http://kong-proxy.$NAMESPACE.svc.cluster.local:80"
    
    if kubectl run smoke-test --rm -i --restart=Never \
        --image=curlimages/curl -- curl -f -s "$api_gateway_url/health" &> /dev/null; then
        log_success "API Gateway smoke test passed"
    else
        log_error "API Gateway smoke test failed"
        return 1
    fi
    
    # Test database connection
    if kubectl run db-test --rm -i --restart=Never \
        --image=postgres:15 -- psql "postgresql://trading_journal_user:complex-password-change-me@trading-journal-db-rw.$NAMESPACE.svc.cluster.local:5432/trading_journal" \
        -c "SELECT 1;" &> /dev/null; then
        log_success "Database smoke test passed"
    else
        log_error "Database smoke test failed"
        return 1
    fi
    
    log_success "Smoke tests passed"
}

# Show deployment summary
show_summary() {
    log_info "Deployment Summary"
    echo "===================="
    echo "Environment: $ENVIRONMENT"
    echo "Namespace: $NAMESPACE"
    echo ""
    echo "Services:"
    kubectl get services --namespace="$NAMESPACE"
    echo ""
    echo "Pods:"
    kubectl get pods --namespace="$NAMESPACE"
    echo ""
    echo "Ingress:"
    kubectl get ingress --namespace="$NAMESPACE" || echo "No ingress resources found"
    echo ""
    echo "Access URLs:"
    echo "API Gateway: http://kong-proxy.$NAMESPACE.svc.cluster.local:80"
    echo "Grafana: http://grafana.monitoring.svc.cluster.local:3000"
    echo "Prometheus: http://prometheus.monitoring.svc.cluster.local:9090"
    echo "Jaeger: http://jaeger.monitoring.svc.cluster.local:16686"
}

# Cleanup function
cleanup() {
    log_info "Cleaning up temporary resources..."
    kubectl delete pod health-check-* --namespace="$NAMESPACE" --ignore-not-found=true &> /dev/null || true
    kubectl delete pod smoke-test --namespace="$NAMESPACE" --ignore-not-found=true &> /dev/null || true
    kubectl delete pod db-test --namespace="$NAMESPACE" --ignore-not-found=true &> /dev/null || true
}

# Main deployment function
main() {
    log_info "Starting Trading Journal Pro deployment..."
    log_info "Environment: $ENVIRONMENT"
    log_info "Namespace: $NAMESPACE"
    
    # Set up cleanup trap
    trap cleanup EXIT
    
    # Check prerequisites
    check_prerequisites
    
    # Build and push images
    if [[ "${SKIP_BUILD:-false}" != "true" ]]; then
        build_images
    fi
    
    # Deploy infrastructure
    if [[ "${SKIP_INFRA:-false}" != "true" ]]; then
        deploy_infrastructure
    fi
    
    # Deploy monitoring
    if [[ "${SKIP_MONITORING:-false}" != "true" ]]; then
        deploy_monitoring
    fi
    
    # Deploy services
    deploy_services
    
    # Deploy API Gateway
    deploy_api_gateway
    
    # Health checks
    health_check
    
    # Smoke tests
    if [[ "${SKIP_TESTS:-false}" != "true" ]]; then
        smoke_tests
    fi
    
    # Show summary
    show_summary
    
    log_success "Deployment completed successfully!"
}

# Handle script arguments
case "${1:-}" in
    "development"|"staging"|"production")
        main "$@"
        ;;
    "build-only")
        build_images
        ;;
    "infra-only")
        check_prerequisites
        deploy_infrastructure
        ;;
    "monitoring-only")
        check_prerequisites
        deploy_monitoring
        ;;
    "health-check")
        check_prerequisites
        health_check
        ;;
    "smoke-test")
        check_prerequisites
        smoke_tests
        ;;
    "cleanup")
        cleanup
        ;;
    "help"|"-h"|"--help")
        echo "Usage: $0 [ENVIRONMENT] [OPTIONS]"
        echo ""
        echo "Environments:"
        echo "  development  Deploy to development environment"
        echo "  staging      Deploy to staging environment"
        echo "  production   Deploy to production environment"
        echo ""
        echo "Options:"
        echo "  build-only   Only build and push Docker images"
        echo "  infra-only   Only deploy infrastructure"
        echo "  monitoring-only  Only deploy monitoring stack"
        echo "  health-check Run health checks"
        echo "  smoke-test   Run smoke tests"
        echo "  cleanup      Clean up temporary resources"
        echo "  help         Show this help message"
        echo ""
        echo "Environment Variables:"
        echo "  SKIP_BUILD=true    Skip Docker build"
        echo "  SKIP_INFRA=true    Skip infrastructure deployment"
        echo "  SKIP_MONITORING=true Skip monitoring deployment"
        echo "  SKIP_TESTS=true    Skip health checks and smoke tests"
        ;;
    *)
        log_error "Invalid environment: ${1:-}"
        echo "Use '$0 help' for usage information"
        exit 1
        ;;
esac
