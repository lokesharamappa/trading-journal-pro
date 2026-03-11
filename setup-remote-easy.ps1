# Trading Journal Pro - Easy Remote Repository Setup
# Simple setup for GitHub with your email r.lokesha@gmail.com

Write-Host "Trading Journal Pro - Easy GitHub Setup" -ForegroundColor Green
Write-Host "=====================================" -ForegroundColor Green

Write-Host "This script will help you set up your GitHub repository." -ForegroundColor Blue
Write-Host "Your email is configured: r.lokesha@gmail.com" -ForegroundColor Yellow
Write-Host ""

# Check if Git is available
try {
    $gitVersion = git --version 2>$null
    Write-Host "Git is available: $gitVersion" -ForegroundColor Green
} catch {
    Write-Host "Git is not available. Please restart PowerShell after Git installation." -ForegroundColor Red
    Write-Host "Or run Git directly from: C:\Program Files\Git\bin\git.exe" -ForegroundColor Yellow
    exit 1
}

# Check current directory
$currentDir = Get-Location
Write-Host "Current directory: $currentDir" -ForegroundColor Blue

# Check if we're in the right directory
if (-not (Test-Path "setup-remote-easy.ps1")) {
    Write-Host "Please run this script from the trading_journal directory." -ForegroundColor Red
    Write-Host "Navigate to: C:\Users\Lokesha_Ramappa\CascadeProjects\windsurf-project\trading_journal" -ForegroundColor Yellow
    exit 1
}

# Check Git status
try {
    $gitStatus = git status --porcelain 2>$null
    if ($gitStatus) {
        Write-Host "Git repository status:" -ForegroundColor Blue
        git status --short
    }
} catch {
    Write-Host "Git repository not found or not accessible." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "=== GITHUB SETUP INSTRUCTIONS ===" -ForegroundColor Cyan
Write-Host ""

Write-Host "Step 1: Create GitHub Repository" -ForegroundColor Yellow
Write-Host "1. Open https://github.com in your browser" -ForegroundColor White
Write-Host "2. Sign in with: r.lokesha@gmail.com" -ForegroundColor White
Write-Host "3. Click the '+' button in the top right" -ForegroundColor White
Write-Host "4. Select 'New repository'" -ForegroundColor White
Write-Host "5. Repository name: trading-journal-pro" -ForegroundColor White
Write-Host "6. Description: Trading Journal Pro - Cloud-native microservices platform" -ForegroundColor White
Write-Host "7. Choose 'Public' or 'Private' (your choice)" -ForegroundColor White
Write-Host "8. IMPORTANT: DO NOT initialize with README, .gitignore, or license" -ForegroundColor White
Write-Host "9. Click 'Create repository'" -ForegroundColor White
Write-Host ""

$continue = Read-Host "Press Enter after you've created the repository on GitHub"

Write-Host "Step 2: Get Your GitHub Username" -ForegroundColor Yellow
$username = Read-Host "Enter your GitHub username"

if (-not $username) {
    Write-Host "Username is required. Please run the script again." -ForegroundColor Red
    exit 1
}

Write-Host "Step 3: Connect and Push to GitHub" -ForegroundColor Yellow
$repoUrl = "https://github.com/$username/trading-journal-pro.git"

Write-Host "Repository URL: $repoUrl" -ForegroundColor Blue
Write-Host ""

# Check if remote already exists
try {
    $remoteUrl = git remote get-url origin 2>$null
    if ($remoteUrl) {
        Write-Host "Remote already exists: $remoteUrl" -ForegroundColor Yellow
        $updateRemote = Read-Host "Do you want to update it? (y/n)"
        if ($updateRemote -eq 'y' -or $updateRemote -eq 'Y') {
            git remote set-url origin $repoUrl
            Write-Host "Remote URL updated." -ForegroundColor Green
        }
    } else {
        Write-Host "Adding remote origin..." -ForegroundColor Blue
        git remote add origin $repoUrl
        Write-Host "Remote added successfully." -ForegroundColor Green
    }
} catch {
    Write-Host "Adding remote origin..." -ForegroundColor Blue
    git remote add origin $repoUrl
    Write-Host "Remote added successfully." -ForegroundColor Green
}

Write-Host ""
Write-Host "Pushing to GitHub..." -ForegroundColor Blue

try {
    # Ensure main branch exists
    $mainBranch = git branch --show-current 2>$null
    if (-not $mainBranch) {
        Write-Host "Creating main branch..." -ForegroundColor Blue
        git branch -M main
    }
    
    # Push to GitHub
    git push -u origin main
    
    Write-Host ""
    Write-Host "🎉 SUCCESS! Your repository is now on GitHub!" -ForegroundColor Green
    Write-Host ""
    Write-Host "Repository URL: https://github.com/$username/trading-journal-pro" -ForegroundColor Cyan
    Write-Host "Your email: r.lokesha@gmail.com" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "You can now access your Trading Journal Pro from anywhere in the world!" -ForegroundColor Green
    Write-Host ""
    
} catch {
    Write-Host "Error pushing to GitHub. Please check:" -ForegroundColor Red
    Write-Host "1. Your GitHub username is correct" -ForegroundColor Yellow
    Write-Host "2. The repository exists on GitHub" -ForegroundColor Yellow
    Write-Host "3. You have internet connection" -ForegroundColor Yellow
    Write-Host "4. Your GitHub credentials are set up" -ForegroundColor Yellow
    Write-Host ""
    Write-Host "Manual commands to try:" -ForegroundColor Blue
    Write-Host "git remote add origin https://github.com/$username/trading-journal-pro.git" -ForegroundColor Gray
    Write-Host "git branch -M main" -ForegroundColor Gray
    Write-Host "git push -u origin main" -ForegroundColor Gray
    exit 1
}

Write-Host "=== NEXT STEPS ===" -ForegroundColor Cyan
Write-Host ""
Write-Host "1. Verify your repository: https://github.com/$username/trading-journal-pro" -ForegroundColor White
Write-Host "2. Test cloning on another device:" -ForegroundColor White
Write-Host "   git clone https://github.com/$username/trading-journal-pro.git" -ForegroundColor Gray
Write-Host "3. Start coding and push changes:" -ForegroundColor White
Write-Host "   git add ." -ForegroundColor Gray
Write-Host "   git commit -m 'Your changes'" -ForegroundColor Gray
Write-Host "   git push" -ForegroundColor Gray
Write-Host ""
Write-Host "Your Trading Journal Pro is now globally accessible! 🌍" -ForegroundColor Green
