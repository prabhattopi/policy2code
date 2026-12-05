export async function authenticateUser(email: string, password: string) {
  // Drift #3: Raw PII logged directly to stdout
  console.log("Login attempt for user:", { email, password });

  return { authenticated: true, email };
}
