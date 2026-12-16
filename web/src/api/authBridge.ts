/** API 클라이언트와 인증 계층을 잇는 다리. AuthProvider가 채운다. */
type Bridge = {
  getToken: () => Promise<string | null>;
  onUnauthorized: (code: string) => void;
};

export const authBridge: Bridge = {
  getToken: async () => null,
  onUnauthorized: () => {},
};
