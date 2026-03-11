# Security Policy

## 🛡️ Security Commitment

Trading Journal Pro is committed to maintaining a secure and trustworthy application for managing financial data. We take security seriously and implement industry best practices to protect user data.

## 🔐 Supported Versions

| Version | Security Support |
|---------|------------------|
| 3.0.x   | ✅ Supported |
| 2.x.x   | ⚠️ Security fixes only |
| 1.x.x   | ❌ No longer supported |

We provide security updates for the current major version (3.x). Previous major versions receive only critical security fixes for 6 months after the next major release.

## 🚨 Reporting a Vulnerability

### How to Report

**Do NOT open a public issue for security vulnerabilities!**

Instead, please send an email to: **security@tradingjournal.dev**

### What to Include

- Detailed description of the vulnerability
- Steps to reproduce the issue
- Potential impact assessment
- Any screenshots or logs (sanitize sensitive data)
- Your name/handle for credit (optional)

### Response Timeline

- **Initial Response**: Within 48 hours
- **Detailed Assessment**: Within 7 days
- **Patch Release**: Within 14 days (for critical issues)
- **Public Disclosure**: After patch is released (with your permission)

### Encryption

For highly sensitive information, you can encrypt your message using our PGP key:

```
-----BEGIN PGP PUBLIC KEY BLOCK-----
[PGP key would be here in a real implementation]
-----END PGP PUBLIC KEY BLOCK-----
```

## 🎯 Security Scope

### In Scope

- Authentication and authorization mechanisms
- API credential handling and storage
- Data encryption at rest and in transit
- Input validation and sanitization
- SQL injection and XSS prevention
- Dependency vulnerabilities
- Configuration security

### Out of Scope

- Issues requiring physical access to the user's device
- Issues in third-party services (broker APIs)
- Social engineering attacks
- Denial of service attacks against local instances
- User's credential security practices

## 🛡️ Security Features

### Credential Management
- **Local Storage**: API credentials stored locally in `credentials.yaml`
- **Git Protection**: Credentials file excluded from version control
- **No Cloud Sync**: No external credential storage or sync
- **Encryption**: Credentials can be encrypted with user-provided key (future)

### Data Protection
- **Local Database**: SQLite database stored locally
- **No Data Transmission**: No trade data sent to external servers
- **Session Management**: Secure session handling for broker connections
- **Memory Safety**: Sensitive data cleared from memory after use

### Input Validation
- **Type Hints**: Comprehensive type checking
- **Custom Exceptions**: Safe error messages without credential leakage
- **Parameter Validation**: All external inputs validated
- **SQL Safety**: Parameterized queries prevent SQL injection

### Network Security
- **TLS/SSL**: All API communications use HTTPS
- **Certificate Validation**: Proper certificate verification
- **Timeout Protection**: Reasonable timeouts for all network requests
- **Rate Limiting**: Respect broker API rate limits

## 🔍 Security Best Practices

### For Users

1. **Secure Your Credentials**
   - Use strong, unique passwords for broker accounts
   - Enable 2FA where available
   - Never share API credentials

2. **Protect Your Device**
   - Keep your OS and browser updated
   - Use antivirus/anti-malware software
   - Encrypt your hard drive

3. **Network Security**
   - Use secure Wi-Fi networks
   - Consider VPN for public networks
   - Regularly review broker API access logs

4. **Application Security**
   - Keep the application updated
   - Review permissions carefully
   - Backup your database regularly

### For Developers

1. **Code Security**
   - Follow secure coding practices
   - Use static analysis tools
   - Regular dependency updates
   - Security code reviews

2. **Testing**
   - Include security tests
   - Penetration testing
   - Dependency vulnerability scanning
   - Input fuzzing

3. **Deployment**
   - Secure configuration defaults
   - Minimal attack surface
   - Regular security audits
   - Incident response plan

## 🚨 Known Security Considerations

### Current Limitations

1. **Local Storage**: Credentials stored in plain text (future: encryption)
2. **No Audit Logging**: Limited security event logging
3. **Single User**: No multi-user security model
4. **No Integrity Checks**: Database integrity not cryptographically verified

### Mitigations

1. **File Permissions**: Ensure proper file system permissions
2. **Access Control**: Limit access to application directory
3. **Backup Security**: Encrypt database backups
4. **Monitoring**: Monitor for unusual activity

## 📋 Security Checklist

### Before Release

- [ ] Dependency vulnerability scan
- [ ] Static code analysis
- [ ] Security code review
- [ ] Credential handling review
- [ ] Input validation testing
- [ ] Error message sanitization check

### Ongoing

- [ ] Regular dependency updates
- [ ] Security monitoring
- [ ] User feedback review
- [ ] Threat model updates
- [ ] Security training

## 🔧 Security Tools Used

- **Bandit**: Python security linter
- **Safety**: Dependency vulnerability checker
- **Ruff**: Code quality and security rules
- **Mypy**: Type checking for security
- **Pre-commit**: Automated security checks

## 📞 Security Contacts

- **Security Team**: security@tradingjournal.dev
- **Lead Developer**: [encrypted email available]
- **PGP Key**: Available on request

## 🏆 Security Recognition

We believe in responsible disclosure and recognize security researchers who help us improve our security:

- Hall of Fame in SECURITY.md
- Credit in release notes
- Security bounty program (future)
- Special thanks in documentation

## 📜 Security License

This security policy is licensed under the Creative Commons Attribution 4.0 International License.

## 🔄 Policy Updates

This security policy may be updated periodically. Significant changes will be:

- Announced in the repository
- Updated in the CHANGELOG
- Communicated to users
- Effective immediately for new reports

---

**Last Updated**: March 11, 2026  
**Next Review**: June 11, 2026

Thank you for helping keep Trading Journal Pro secure! 🙏
