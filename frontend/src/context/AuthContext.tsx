import React, { createContext, useContext, useState, useEffect } from 'react';
import type { User } from '../features/personalization/types';
import { getMe, logoutUser, googleOAuthLogin } from '../api/auth';

interface AuthContextType {
  // Non-null only as an in-memory "authenticated" marker. The actual
  // session token lives in the httpOnly cookie and is never exposed to JS.
  token: string | null;
  user: User | null;
  login: (token?: string) => Promise<void>;
  loginWithGoogle: (credential: string) => Promise<void>;
  logout: () => void;
  loading: boolean;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const loadCurrentUser = async () => {
    try {
      const u = await getMe();
      setUser(u);
      setToken('cookie-session');
      return true;
    } catch (err) {
      setToken(null);
      setUser(null);
      return false;
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadCurrentUser();
  }, []);

  const login = async (_token?: string) => {
    // The session cookie is set by the login response; just load /me.
    void _token;
    await loadCurrentUser();
  };

  const loginWithGoogle = async (credential: string) => {
    await googleOAuthLogin(credential);
    if (!(await loadCurrentUser())) throw new Error("Google authentication failed.");
  };

  const logout = async () => {
    await logoutUser();
    localStorage.removeItem('fieldforesight_active_forecast');
    setToken(null);
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ token, user, login, loginWithGoogle, logout, loading }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
