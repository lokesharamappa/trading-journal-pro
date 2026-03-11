# Trading Journal Pro - Remote Repository Setup
# Set up remote repository and push your code

Write-Host "Trading Journal Pro - Remote Repository Setup" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green

Write-Host "Your Git is configured with:" -ForegroundColor Blue
git config --global user.email
git config --global user.name

Write-Host "" -ForegroundColor White
Write-Host "Choose your Git platform:" -ForegroundColor Yellow
Write-Host "1. GitHub (recommended)" -ForegroundColor White
Write-Host "2. GitLab" -ForegroundColor White
Write-Host "3. Bitbucket" -ForegroundColor White
Write-Host "4. Manual setup" -ForegroundColor White

$platform = Read-Host "Enter your choice (1-4)"

switch ($platform) {
    "1" {
        Write-Host "Setting up GitHub repository..." -ForegroundColor Blue
        Write-Host "Step 1: Create GitHub repository" -ForegroundColor Yellow
        Write-Host "1. Open https://github.com in your browser" -ForegroundColor White
        Write-Host "2. Sign in with r.lokesha@gmail.com" -ForegroundColor White
        Write-Host "3. Click the '+' button in the top right" -ForegroundColor White
        Write-Host "4. Select 'New repository'" -ForegroundColor White
        Write-Host "5. Repository name: trading-journal-pro" -ForegroundColor White
        Write-Host "6. Description: Trading Journal Pro - Cloud-native microservices platform" -ForegroundColor White
        Write-Host "7. Choose 'Public' or 'Private' as you prefer" -ForegroundColor White
        Write-Host "8. DO NOT initialize with README, .gitignore, or license (we already have them)" -ForegroundColor White
        Write-Host "9. Click 'Create repository'" -ForegroundColor White
        Write-Host "" -ForegroundColor White
        
        $continue = Read-Host "Press Enter after you've created the repository on GitHub"
        
        Write-Host "Step 2: Connect and push to GitHub" -ForegroundColor Yellow
        Write-Host "Choose authentication method:" -ForegroundColor White
        Write-Host "1. HTTPS (easier, requires password)" -ForegroundColor White
        Write-Host "2. SSH (more secure, requires SSH key setup)" -ForegroundColor White
        
        $authMethod = Read-Host "Enter your choice (1-2)"
        
        if ($authMethod -eq "1") {
            # HTTPS method
            $repoUrl = "https://github.com/" + (Read-Host "Enter your GitHub username") + "/trading-journal-pro.git"
            
            Write-Host "Adding remote origin..." -ForegroundColor Blue
            git remote add origin $repoUrl
            
            Write-Host "Pushing to GitHub..." -ForegroundColor Blue
            git branch -M main
            git push -u origin main
            
            Write-Host "Repository successfully pushed to GitHub!" -ForegroundColor Green
            Write-Host "You can now access your code at: $repoUrl" -ForegroundColor Green
            
        } elseif ($authMethod -eq "2") {
            # SSH method
            Write-Host "Setting up SSH keys for GitHub..." -ForegroundColor Blue
            
            # Generate SSH key
            $sshDir = "$env:USERPROFILE\.ssh"
            $sshKeyPath = "$sshDir\id_ed25519"
            
            if (-not (Test-Path $sshKeyPath)) {
                Write-Host "Generating SSH key..." -ForegroundColor Blue
                ssh-keygen -t ed25519 -C "r.lokesha@gmail.com" -f $sshKeyPath -N ""
                
                # Display public key
                Write-Host "Your SSH public key:" -ForegroundColor Yellow
                Get-Content "$sshKeyPath.pub"
                
                Write-Host "Step 3: Add SSH key to GitHub" -ForegroundColor Yellow
                Write-Host "1. Go to https://github.com/settings/keys" -ForegroundColor White
                Write-Host "2. Click 'New SSH key'" -ForegroundColor White
                Write-Host "3. Title: Trading Journal Pro" -ForegroundColor White
                Write-Host "4. Copy the public key above and paste it in the 'Key' field" -ForegroundColor White
                Write-Host "5. Click 'Add SSH key'" -ForegroundColor White
                
                $sshAdded = Read-Host "Press Enter after you've added the SSH key to GitHub"
            }
            
            $repoUrl = "git@github.com:" + (Read-Host "Enter your GitHub username") + "/trading-journal-pro.git"
            
            Write-Host "Adding remote origin..." -ForegroundColor Blue
            git remote add origin $repoUrl
            
            Write-Host "Pushing to GitHub..." -ForegroundColor Blue
            git branch -M main
            git push -u origin main
            
            Write-Host "Repository successfully pushed to GitHub using SSH!" -ForegroundColor Green
            Write-Host "You can now access your code at: https://github.com/" + (Read-Host "Enter your GitHub username") + "/trading-journal-pro" -ForegroundColor Green
        }
    }
    
    "2" {
        Write-Host "Setting up GitLab repository..." -ForegroundColor Blue
        Write-Host "Step 1: Create GitLab repository" -ForegroundColor Yellow
        Write-Host "1. Open https://gitlab.com in your browser" -ForegroundColor White
        Write-Host "2. Sign in with r.lokesha@gmail.com" -ForegroundColor White
        Write-Host "3. Click 'New project'" -ForegroundColor White
        Write-Host "4. 'Create blank project'" -ForegroundColor White
        Write-Host "5. Project name: trading-journal-pro" -ForegroundColor White
        Write-Host "6. Description: Trading Journal Pro - Cloud-native microservices platform" -ForegroundColor White
        Write-Host "7. Choose 'Public' or 'Private' as you prefer" -ForegroundColor White
        Write-Host "8. Click 'Create project'" -ForegroundColor White
        Write-Host "" -ForegroundColor White
        
        $continue = Read-Host "Press Enter after you've created the repository on GitLab"
        
        Write-Host "Step 2: Connect and push to GitLab" -ForegroundColor Yellow
        $repoUrl = "https://gitlab.com/" + (Read-Host "Enter your GitLab username") + "/trading-journal-pro.git"
        
        Write-Host "Adding remote origin..." -ForegroundColor Blue
        git remote add origin $repoUrl
        
        Write-Host "Pushing to GitLab..." -ForegroundColor Blue
        git branch -M main
        git push -u origin main
        
        Write-Host "Repository successfully pushed to GitLab!" -ForegroundColor Green
        Write-Host "You can now access your code at: $repoUrl" -ForegroundColor Green
    }
    
    "3" {
        Write-Host "Setting up Bitbucket repository..." -ForegroundColor Blue
        Write-Host "Step 1: Create Bitbucket repository" -ForegroundColor Yellow
        Write-Host "1. Open https://bitbucket.org in your browser" -ForegroundColor White
        Write-Host "2. Sign in with r.lokesha@gmail.com" -ForegroundColor White
        Write-Host "3. Click 'Create' → 'Repository'" -ForegroundColor White
        Write-Host "4. Repository name: trading-journal-pro" -ForegroundColor White
        Write-Host "5. Description: Trading Journal Pro - Cloud-native microservices platform" -ForegroundColor White
        Write-Host "6. Choose 'Public' or 'Private' as you prefer" -ForegroundColor White
        Write-Host "7. Click 'Create repository'" -ForegroundColor White
        Write-Host "" -ForegroundColor White
        
        $continue = Read-Host "Press Enter after you've created the repository on Bitbucket"
        
        Write-Host "Step 2: Connect and push to Bitbucket" -ForegroundColor Yellow
        $repoUrl = "https://bitbucket.org/" + (Read-Host "Enter your Bitbucket username") + "/trading-journal-pro.git"
        
        Write-Host "Adding remote origin..." -ForegroundColor Blue
        git remote add origin $repoUrl
        
        Write-Host "Pushing to Bitbucket..." -ForegroundColor Blue
        git branch -M main
        git push -u origin main
        
        Write-Host "Repository successfully pushed to Bitbucket!" -ForegroundColor Green
        Write-Host "You can now access your code at: $repoUrl" -ForegroundColor Green
    }
    
    "4" {
        Write-Host "Manual setup..." -ForegroundColor Blue
        $repoUrl = Read-Host "Enter your repository URL (HTTPS or SSH)"
        
        if ($repoUrl) {
            Write-Host "Adding remote origin..." -ForegroundColor Blue
            git remote add origin $repoUrl
            
            Write-Host "Pushing to remote repository..." -ForegroundColor Blue
            git branch -M main
            git push -u origin main
            
            Write-Host "Repository successfully pushed!" -ForegroundColor Green
            Write-Host "You can now access your code at: $repoUrl" -ForegroundColor Green
        }
    }
    
    default {
        Write-Host "Invalid option. Please run the script again." -ForegroundColor Red
        exit 1
    }
}

# Display repository information
Write-Host "" -ForegroundColor White
Write-Host "Repository Information:" -ForegroundColor Blue
Write-Host "Remote URL:" -ForegroundColor White
git remote get-url origin
Write-Host "Current branch:" -ForegroundColor White
git branch --show-current
Write-Host "Last commit:" -ForegroundColor White
git log -1 --oneline

Write-Host "" -ForegroundColor White
Write-Host "Access Your Code From Anywhere:" -ForegroundColor Green
Write-Host "1. On any computer with Git installed:" -ForegroundColor White
Write-Host "   git clone " + (git remote get-url origin) -ForegroundColor Gray
Write-Host "2. Make changes to your code" -ForegroundColor White
Write-Host "3. Add and commit changes:" -ForegroundColor White
Write-Host "   git add ." -ForegroundColor Gray
Write-Host "   git commit -m 'Your changes'" -ForegroundColor Gray
Write-Host "4. Push to remote:" -ForegroundColor White
Write-Host "   git push" -ForegroundColor Gray

Write-Host "" -ForegroundColor White
Write-Host "Your Trading Journal Pro is now ready for global access! 🚀" -ForegroundColor Green
Write-Host "Email configured: r.lokesha@gmail.com" -ForegroundColor Green
Write-Host "Repository: " + (git remote get-url origin) -ForegroundColor Green
