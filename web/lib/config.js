// Values are set at build time from the NEXT_PUBLIC_* variables. None of them are secrets.
export const config = {
  apiUrl: process.env.NEXT_PUBLIC_API_URL,
  cognitoDomain: process.env.NEXT_PUBLIC_COGNITO_DOMAIN,
  clientId: process.env.NEXT_PUBLIC_COGNITO_CLIENT_ID,
};
