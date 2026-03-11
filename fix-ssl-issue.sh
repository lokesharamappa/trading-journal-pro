#!/bin/bash

# Trading Journal Pro - Fix SSL Certificate Issue
# Run this script in Git Bash to fix SSL certificate problems

echo "Trading Journal Pro - SSL Certificate Fix"
echo "=========================================="

echo "Current Git SSL settings:"
git config --global --get http.sslVerify
echo ""

echo "Fixing SSL certificate issue..."
echo "Option 1: Disable SSL verification (temporary fix)"
echo "Option 2: Update CA certificates (permanent fix)"
echo "Option 3: Use SSH instead of HTTPS (recommended)"
echo ""

read -p "Choose an option (1-3): " choice

case $choice in
    1)
        echo "Disabling SSL verification..."
        git config --global http.sslVerify false
        echo "SSL verification disabled."
        echo "Now try: git push -u origin main"
        ;;
    2)
        echo "Updating CA certificates..."
        echo "This requires manual intervention. Please try:"
        echo "1. Update your Git installation"
        echo "2. Or use Option 1 as temporary fix"
        echo "3. Or use Option 3 (SSH) as permanent solution"
        ;;
    3)
        echo "Setting up SSH for GitHub..."
        echo ""
        echo "Step 1: Generate SSH key"
        if [ ! -f ~/.ssh/id_ed25519 ]; then
            ssh-keygen -t ed25519 -C "r.lokesha@gmail.com" -f ~/.ssh/id_ed25519 -N ""
        else
            echo "SSH key already exists."
        fi
        
        echo ""
        echo "Step 2: Display your public key"
        echo "Copy this public key and add it to GitHub:"
        echo "https://github.com/settings/keys"
        echo ""
        cat ~/.ssh/id_ed25519.pub
        echo ""
        
        read -p "Press Enter after you've added the SSH key to GitHub..."
        
        echo ""
        echo "Step 3: Update remote URL to use SSH"
        git remote set-url origin git@github.com:lokesharamappa/trading-journal-pro.git
        
        echo ""
        echo "Remote URL updated to SSH."
        echo "Now try: git push -u origin main"
        ;;
    *)
        echo "Invalid option. Please run the script again."
        ;;
esac

echo ""
echo "Current Git configuration:"
git config --global --list | grep -E "(ssl|remote)"
