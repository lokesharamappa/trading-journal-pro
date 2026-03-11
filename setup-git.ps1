# Trading Journal Pro - Git Setup Script
# Configure Git with your credentials and set up repository

Write-Host "Trading Journal Pro - Git Setup" -ForegroundColor Green
Write-Host "=================================" -ForegroundColor Green

# Check if Git is installed
try {
    $gitVersion = git --version 2>$null
    Write-Host "Git is already installed: $gitVersion" -ForegroundColor Green
} catch {
    Write-Host "Git is not installed. Installing Git..." -ForegroundColor Yellow
    
    # Download Git installer
    $gitInstallerUrl = "https://github.com/git-for-windows/git/releases/download/v2.40.1.windows.1/Git-2.40.1-64-bit.exe"
    $installerPath = "$env:TEMP\git-installer.exe"
    
    Write-Host "Downloading Git installer..." -ForegroundColor Blue
    Invoke-WebRequest -Uri $gitInstallerUrl -OutFile $installerPath
    
    Write-Host "Installing Git..." -ForegroundColor Blue
    Start-Process -FilePath $installerPath -ArgumentList "/VERYSILENT", "/NORESTART" -Wait
    
    # Clean up
    Remove-Item $installerPath -Force
    
    # Refresh PATH
    $env:PATH = [System.Environment]::GetEnvironmentVariable("PATH", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("PATH", "User")
    
    Write-Host "Git installation completed!" -ForegroundColor Green
}

# Configure Git with your email
Write-Host "Configuring Git with your email..." -ForegroundColor Blue
git config --global user.email "r.lokesha@gmail.com"

# Ask for your name
$gitName = Read-Host "Please enter your full name for Git commits"
git config --global user.name $gitName

# Configure default branch name
git config --global init.defaultBranch main

# Configure Git credentials helper (for secure password storage)
git config --global credential.helper manager-core

# Initialize Git repository if not already initialized
if (-not (Test-Path ".git")) {
    Write-Host "Initializing Git repository..." -ForegroundColor Blue
    git init
    
    # Add all files
    git add .
    
    # Create initial commit
    git commit -m "Initial commit: Trading Journal Pro v3.0 with microservices architecture"
    
    Write-Host "Git repository initialized!" -ForegroundColor Green
} else {
    Write-Host "Git repository already exists." -ForegroundColor Yellow
}

# Show current Git configuration
Write-Host "Current Git Configuration:" -ForegroundColor Blue
git config --list | Where-Object { $_ -match "user\." }

# Check if remote repository exists
$remoteUrl = git remote get-url origin 2>$null
if ($remoteUrl) {
    Write-Host "Remote repository already configured: $remoteUrl" -ForegroundColor Green
} else {
    Write-Host "No remote repository configured." -ForegroundColor Yellow
    $setupRemote = Read-Host "Would you like to set up a remote repository? (y/n)"
    
    if ($setupRemote -eq 'y' -or $setupRemote -eq 'Y') {
        Write-Host "To set up a remote repository, you have several options:" -ForegroundColor Blue
        Write-Host "1. GitHub (recommended)" -ForegroundColor White
        Write-Host "2. GitLab" -ForegroundColor White
        Write-Host "3. Bitbucket" -ForegroundColor White
        Write-Host "4. Self-hosted" -ForegroundColor White
        
        $platform = Read-Host "Choose your platform (1-4)"
        
        switch ($platform) {
            "1" {
                Write-Host "Setting up GitHub repository..." -ForegroundColor Blue
                Write-Host "Please follow these steps:" -ForegroundColor Yellow
                Write-Host "1. Go to https://github.com and sign in with r.lokesha@gmail.com" -ForegroundColor White
                Write-Host "2. Click '+' button and select 'New repository'" -ForegroundColor White
                Write-Host "3. Name it 'trading-journal-pro'" -ForegroundColor White
                Write-Host "4. Choose 'Public' or 'Private' as you prefer" -ForegroundColor White
                Write-Host "5. Click 'Create repository'" -ForegroundColor White
                Write-Host "6. Copy the repository URL (HTTPS)" -ForegroundColor White
                
                $repoUrl = Read-Host "Paste the repository URL here"
                
                if ($repoUrl) {
                    git remote add origin $repoUrl
                    git branch -M main
                    git push -u origin main
                    Write-Host "Repository connected and pushed to GitHub!" -ForegroundColor Green
                }
            }
            "2" {
                Write-Host "Setting up GitLab repository..." -ForegroundColor Blue
                Write-Host "Please follow these steps:" -ForegroundColor Yellow
                Write-Host "1. Go to https://gitlab.com and sign in with r.lokesha@gmail.com" -ForegroundColor White
                Write-Host "2. Click 'New project'" -ForegroundColor White
                Write-Host "3. Name it 'trading-journal-pro'" -ForegroundColor White
                Write-Host "4. Choose 'Public' or 'Private' as you prefer" -ForegroundColor White
                Write-Host "5. Click 'Create project'" -ForegroundColor White
                Write-Host "6. Copy the repository URL (HTTPS)" -ForegroundColor White
                
                $repoUrl = Read-Host "Paste the repository URL here"
                
                if ($repoUrl) {
                    git remote add origin $repoUrl
                    git branch -M main
                    git push -u origin main
                    Write-Host "Repository connected and pushed to GitLab!" -ForegroundColor Green
                }
            }
            "3" {
                Write-Host "Setting up Bitbucket repository..." -ForegroundColor Blue
                Write-Host "Please follow these steps:" -ForegroundColor Yellow
                Write-Host "1. Go to https://bitbucket.org and sign in with r.lokesha@gmail.com" -ForegroundColor White
                Write-Host "2. Click 'Create' and select 'Repository'" -ForegroundColor White
                Write-Host "3. Name it 'trading-journal-pro'" -ForegroundColor White
                Write-Host "4. Choose 'Public' or 'Private' as you prefer" -ForegroundColor White
                Write-Host "5. Click 'Create repository'" -ForegroundColor White
                Write-Host "6. Copy the repository URL (HTTPS)" -ForegroundColor White
                
                $repoUrl = Read-Host "Paste the repository URL here"
                
                if ($repoUrl) {
                    git remote add origin $repoUrl
                    git branch -M main
                    git push -u origin main
                    Write-Host "Repository connected and pushed to Bitbucket!" -ForegroundColor Green
                }
            }
            "4" {
                $repoUrl = Read-Host "Enter your self-hosted repository URL"
                if ($repoUrl) {
                    git remote add origin $repoUrl
                    git branch -M main
                    git push -u origin main
                    Write-Host "Repository connected and pushed to self-hosted Git!" -ForegroundColor Green
                }
            }
            default {
                Write-Host "Invalid option. Skipping remote setup." -ForegroundColor Red
            }
        }
    }
}

# Set up SSH keys for secure access
Write-Host "Setting up SSH keys for secure access..." -ForegroundColor Blue
$sshDir = "$env:USERPROFILE\.ssh"

if (-not (Test-Path $sshDir)) {
    New-Item -ItemType Directory -Path $sshDir -Force
}

$sshKeyPath = "$sshDir\id_ed25519"

if (-not (Test-Path $sshKeyPath)) {
    Write-Host "Generating SSH key..." -ForegroundColor Blue
    ssh-keygen -t ed25519 -C "r.lokesha@gmail.com" -f $sshKeyPath -N ""
    
    # Start ssh-agent
    Start-Service ssh-agent 2>$null
    ssh-add $sshKeyPath
    
    Write-Host "SSH key generated!" -ForegroundColor Green
    Write-Host "Public key content:" -ForegroundColor Yellow
    Get-Content "$sshKeyPath.pub"
    
    Write-Host "Add this public key to your Git provider:" -ForegroundColor Blue
    Write-Host "GitHub: https://github.com/settings/keys" -ForegroundColor White
    Write-Host "GitLab: https://gitlab.com/-/profile/keys" -ForegroundColor White
    Write-Host "Bitbucket: https://bitbucket.org/account/user/r.lokesha@gmail.com/ssh-keys/" -ForegroundColor White
}

# Create .gitignore if it doesn't exist
if (-not (Test-Path ".gitignore")) {
    Write-Host "Creating .gitignore file..." -ForegroundColor Blue
    $gitignoreContent = @"
# Python
__pycache__/
*.py[cod]
*$py.class
*.so
.Python
build/
develop-eggs/
dist/
downloads/
eggs/
.eggs/
lib/
lib64/
parts/
sdist/
var/
wheels/
*.egg-info/
.installed.cfg
*.egg
MANIFEST

# Virtual environments
venv/
env/
ENV/
env.bak/
venv.bak/

# IDE
.vscode/
.idea/
*.swp
*.swo
*~

# OS
.DS_Store
.DS_Store?
._*
.Spotlight-V100
.Trashes
ehthumbs.db
Thumbs.db

# Trading Journal specific
credentials.yaml
journal_data.db
*.db
*.sqlite
*.sqlite3

# Logs
*.log
logs/

# Environment variables
.env
.env.local
.env.development.local
.env.test.local
.env.production.local

# Temporary files
*.tmp
*.temp
temp/
tmp/

# Node.js (for frontend)
node_modules/
npm-debug.log*
yarn-debug.log*
yarn-error.log*

# Docker
.dockerignore

# Kubernetes secrets
secrets/
*.key
*.crt
*.pem

# Backup files
*.bak
*.backup
"@
    
    $gitignoreContent | Out-File -FilePath ".gitignore" -Encoding UTF8
    Write-Host ".gitignore file created!" -ForegroundColor Green
}

# Create a helpful README for Git usage
Write-Host "Creating Git usage guide..." -ForegroundColor Blue
$gitGuideContent = @"
# Git Usage Guide for Trading Journal Pro

## Your Configuration
- **Email**: r.lokesha@gmail.com
- **Name**: $gitName
- **Default Branch**: main

## Common Git Commands

### Basic Workflow
```bash
# Check status
git status

# Add changes
git add .

# Commit changes
git commit -m "Your commit message"

# Push to remote
git push

# Pull latest changes
git pull
```

### Branch Management
```bash
# Create new branch
git checkout -b feature/new-feature

# Switch branches
git checkout main

# Merge branches
git merge feature/new-feature

# Delete branch
git branch -d feature/new-feature
```

### Remote Operations
```bash
# Check remote URL
git remote get-url origin

# Change remote URL
git remote set-url origin <new-url>

# Clone repository
git clone <repository-url>
```

## Access Your Code From Anywhere

### Method 1: HTTPS (with password)
```bash
git clone https://github.com/yourusername/trading-journal-pro.git
```

### Method 2: SSH (with SSH keys)
```bash
git clone git@github.com:yourusername/trading-journal-pro.git
```

### Method 3: GitHub Desktop (GUI)
1. Install GitHub Desktop
2. Sign in with r.lokesha@gmail.com
3. Clone your repository

## Syncing Across Devices

### From Another Computer
1. Install Git
2. Configure with same email: `git config --global user.email "r.lokesha@gmail.com"`
3. Clone repository: `git clone <your-repo-url>`
4. Work on your code
5. Push changes: `git push`

### Automatic Sync
- Use GitHub Desktop for automatic sync
- Set up Git hooks for pre-commit checks
- Use GitHub Actions for CI/CD

## Security Tips
- Use SSH keys instead of passwords
- Enable two-factor authentication on your Git provider
- Never commit sensitive data (API keys, passwords)
- Use .gitignore to exclude sensitive files

## Troubleshooting
- If asked for password: use SSH keys instead
- If merge conflicts: use `git merge --abort` to cancel
- If stuck: use `git reset --hard HEAD` to reset
- For help: `git help <command>`

## Repository Structure
Your repository contains:
- `/` - Main application code
- `/microservices/` - Cloud-native microservices
- `/docs/` - Documentation
- `/scripts/` - Utility scripts
- `README.md` - Project documentation
- `ARCHITECTURE.md` - Architecture details
- `CONTRIBUTING.md` - Contribution guidelines

Happy coding! 🚀
"@
    
    $gitGuideContent | Out-File -FilePath "GIT_GUIDE.md" -Encoding UTF8
    Write-Host "Git usage guide created: GIT_GUIDE.md" -ForegroundColor Green

Write-Host "Git setup completed successfully!" -ForegroundColor Green
Write-Host "You can now access your Trading Journal Pro code from anywhere in the world!" -ForegroundColor Green
Write-Host "" -ForegroundColor White
Write-Host "Next steps:" -ForegroundColor Blue
Write-Host "1. Set up a remote repository on GitHub/GitLab/Bitbucket" -ForegroundColor White
Write-Host "2. Push your code to the remote repository" -ForegroundColor White
Write-Host "3. Clone the repository on any other device" -ForegroundColor White
Write-Host "4. Start coding and push changes!" -ForegroundColor White
Write-Host "" -ForegroundColor White
Write-Host "For help, check GIT_GUIDE.md in this directory." -ForegroundColor Yellow
