# Git Usage Guide for Trading Journal Pro

## Your Configuration
- **Email**: r.lokesha@gmail.com
- **Name**: 
- **Default Branch**: main

## Common Git Commands

### Basic Workflow
`ash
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
`

### Branch Management
`ash
# Create new branch
git checkout -b feature/new-feature

# Switch branches
git checkout main

# Merge branches
git merge feature/new-feature

# Delete branch
git branch -d feature/new-feature
`

### Remote Operations
`ash
# Check remote URL
git remote get-url origin

# Change remote URL
git remote set-url origin <new-url>

# Clone repository
git clone <repository-url>
`

## Access Your Code From Anywhere

### Method 1: HTTPS (with password)
`ash
git clone https://github.com/yourusername/trading-journal-pro.git
`

### Method 2: SSH (with SSH keys)
`ash
git clone git@github.com:yourusername/trading-journal-pro.git
`

### Method 3: GitHub Desktop (GUI)
1. Install GitHub Desktop
2. Sign in with r.lokesha@gmail.com
3. Clone your repository

## Syncing Across Devices

### From Another Computer
1. Install Git
2. Configure with same email: git config --global user.email "r.lokesha@gmail.com"
3. Clone repository: git clone <your-repo-url>
4. Work on your code
5. Push changes: git push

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
- If merge conflicts: use git merge --abort to cancel
- If stuck: use git reset --hard HEAD to reset
- For help: git help <command>

## Repository Structure
Your repository contains:
- / - Main application code
- /microservices/ - Cloud-native microservices
- /docs/ - Documentation
- /scripts/ - Utility scripts
- README.md - Project documentation
- ARCHITECTURE.md - Architecture details
- CONTRIBUTING.md - Contribution guidelines

Happy coding! ðŸš€
