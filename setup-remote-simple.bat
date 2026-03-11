@echo off
echo Trading Journal Pro - Remote Repository Setup
echo ==========================================

echo.
echo Your Git is configured with email: r.lokesha@gmail.com
echo.

echo Choose your Git platform:
echo 1. GitHub (recommended)
echo 2. GitLab
echo 3. Bitbucket
echo 4. Manual setup
echo.

set /p platform="Enter your choice (1-4): "

if "%platform%"=="1" goto github
if "%platform%"=="2" goto gitlab
if "%platform%"=="3" goto bitbucket
if "%platform%"=="4" goto manual
goto invalid

:github
echo.
echo Setting up GitHub repository...
echo.
echo Step 1: Create GitHub repository
echo 1. Open https://github.com in your browser
echo 2. Sign in with r.lokesha@gmail.com
echo 3. Click the '+' button in the top right
echo 4. Select 'New repository'
echo 5. Repository name: trading-journal-pro
echo 6. Description: Trading Journal Pro - Cloud-native microservices platform
echo 7. Choose 'Public' or 'Private' as you prefer
echo 8. DO NOT initialize with README, .gitignore, or license
echo 9. Click 'Create repository'
echo.
pause
echo.
echo Step 2: Connect and push to GitHub
set /p username="Enter your GitHub username: "
set repo_url=https://github.com/%username%/trading-journal-pro.git

echo Adding remote origin...
git remote add origin %repo_url%

echo Pushing to GitHub...
git branch -M main
git push -u origin main

echo.
echo Repository successfully pushed to GitHub!
echo You can now access your code at: %repo_url%
goto end

:gitlab
echo.
echo Setting up GitLab repository...
echo.
echo Step 1: Create GitLab repository
echo 1. Open https://gitlab.com in your browser
echo 2. Sign in with r.lokesha@gmail.com
echo 3. Click 'New project'
echo 4. 'Create blank project'
echo 5. Project name: trading-journal-pro
echo 6. Choose 'Public' or 'Private' as you prefer
echo 7. Click 'Create project'
echo.
pause
echo.
echo Step 2: Connect and push to GitLab
set /p username="Enter your GitLab username: "
set repo_url=https://gitlab.com/%username%/trading-journal-pro.git

echo Adding remote origin...
git remote add origin %repo_url%

echo Pushing to GitLab...
git branch -M main
git push -u origin main

echo.
echo Repository successfully pushed to GitLab!
echo You can now access your code at: %repo_url%
goto end

:bitbucket
echo.
echo Setting up Bitbucket repository...
echo.
echo Step 1: Create Bitbucket repository
echo 1. Open https://bitbucket.org in your browser
echo 2. Sign in with r.lokesha@gmail.com
echo 3. Click 'Create' -> 'Repository'
echo 4. Repository name: trading-journal-pro
echo 5. Choose 'Public' or 'Private' as you prefer
echo 6. Click 'Create repository'
echo.
pause
echo.
echo Step 2: Connect and push to Bitbucket
set /p username="Enter your Bitbucket username: "
set repo_url=https://bitbucket.org/%username%/trading-journal-pro.git

echo Adding remote origin...
git remote add origin %repo_url%

echo Pushing to Bitbucket...
git branch -M main
git push -u origin main

echo.
echo Repository successfully pushed to Bitbucket!
echo You can now access your code at: %repo_url%
goto end

:manual
echo.
echo Manual setup...
set /p repo_url="Enter your repository URL (HTTPS or SSH): "

if "%repo_url%"=="" goto invalid

echo Adding remote origin...
git remote add origin %repo_url%

echo Pushing to remote repository...
git branch -M main
git push -u origin main

echo.
echo Repository successfully pushed!
echo You can now access your code at: %repo_url%
goto end

:invalid
echo.
echo Invalid option. Please run the script again.
pause
exit /b 1

:end
echo.
echo Repository Information:
echo Remote URL:
git remote get-url origin
echo Current branch:
git branch --show-current
echo Last commit:
git log -1 --oneline

echo.
echo Access Your Code From Anywhere:
echo 1. On any computer with Git installed:
echo    git clone %repo_url%
echo 2. Make changes to your code
echo 3. Add and commit changes:
echo    git add .
echo    git commit -m "Your changes"
echo 4. Push to remote:
echo    git push

echo.
echo Your Trading Journal Pro is now ready for global access! 
echo Email configured: r.lokesha@gmail.com
echo Repository: %repo_url%
echo.
pause
