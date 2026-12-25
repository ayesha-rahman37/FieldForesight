import React, { createContext, useContext, useState, useEffect, useRef } from 'react';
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

  const latestLoad = useRef(0);
  const loadCurrentUser = async (requireSession = false) => {
    const requestId = ++latestLoad.current;
    try {
      const u = await getMe();
      if (requestId === latestLoad.current) {
        setUser(u);
        setToken('cookie-session');
      }
      return true;
    } catch (err) {
      if (requestId === latestLoad.current) {
        setToken(null);
        setUser(null);
      }
      // A successful authentication POST is not enough: the session cookie
      // must also be accepted by /me. Surface that failure to the form.
      if (requireSession) throw err;
      return false;
    } finally {
      if (requestId === latestLoad.current) setLoading(false);
    }
  };

  useEffect(() => {
    loadCurrentUser();
  }, []);

  const login = async (_token?: string) => {
    // The session cookie is set by the login response; just load /me.
    void _token;
    await loadCurrentUser(true);
  };

  const loginWithGoogle = async (credential: string) => {
    await googleOAuthLogin(credential);
    await loadCurrentUser(true);
  };

  const logout = async () => {
    ++latestLoad.current;
    await logoutUser();
    setLoading(false);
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
