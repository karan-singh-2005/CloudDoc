# Security Notes

- Never commit `.env`, AWS credentials, access-key CSV files, private documents, or the local SQLite database.
- Keep the S3 bucket private and Block Public Access enabled.
- Use a dedicated least-privilege IAM identity or role restricted to the CloudDoc bucket.
- Rotate any AWS credential that appears in a screenshot, terminal recording, chat, or public repository.
- This academic prototype has no user authentication or authorization. Run it locally for the demonstration; do not expose it publicly or store confidential documents without additional security controls.
- Review AWS billing and usage in your own account. Free-plan terms and service pricing may vary by account, date, region, and usage.
