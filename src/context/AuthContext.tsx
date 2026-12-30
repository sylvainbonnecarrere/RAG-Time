/**
 * Contexte d'Authentification - US-FRONT-02
 * Respecte le principe de moindre privilège et ne divulgue aucune information d'existence de compte
 */

import React, { createContext, useContext, useState, useEffect } from 'react';
import { UserDTO } from '../contracts/api-types';
import { defaultApiClient, getApiMode } from '../services/apiClient';

interface AuthContextType {
  user: UserDTO | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
  switchDemoRole: (roleType: 'admin' | 'datascientist' | 'viewer') => void;
  authError: string | null;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserDTO | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [authError, setAuthError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const restoreSession = async () => {
      try {
        const saved = sessionStorage.getItem('ragtime_user_session');
        if (!saved) {
          return;
        }
        if (getApiMode() === 'real' && defaultApiClient.getCurrentUser) {
          const current = await defaultApiClient.getCurrentUser();
          if (active) {
            if (current) {
              setUser(current);
            } else {
              sessionStorage.removeItem('ragtime_user_session');
            }
          }
          return;
        }
        if (active) {
          setUser(JSON.parse(saved));
        }
      } catch {
        // Ignorer l'erreur de restauration ou session absente
      } finally {
        if (active) {
          setIsLoading(false);
        }
      }
    };
    restoreSession();
    return () => {
      active = false;
    };
  }, []);

  const login = async (email: string, password: string = '') => {
    setIsLoading(true);
    setAuthError(null);
    try {
      const effectiveEmail = email.trim() || 'admin@ragtime.local';
      const res = await defaultApiClient.login(effectiveEmail, password);
      const authenticatedUser: UserDTO =
        getApiMode() === 'real'
          ? res.user
          : {
              ...res.user,
              email: effectiveEmail,
              name: effectiveEmail.includes('admin')
                ? 'Admin Sécurité'
                : effectiveEmail.includes('data')
                ? 'Lead Data Scientist'
                : effectiveEmail.includes('auditeur')
                ? 'Auditeur Conformité'
                : effectiveEmail.includes('lecteur')
                ? 'Lecteur Seul'
                : effectiveEmail.split('@')[0],
            };
      setUser(authenticatedUser);
      try {
        sessionStorage.setItem('ragtime_user_session', JSON.stringify(authenticatedUser));
      } catch {
        // En cas de restriction de stockage
      }
    } catch (err) {
      // Règle de sécurité 07-security-model.md : Message générique sans divulgation
      setAuthError('Identifiants invalides ou compte inactif.');
      throw err;
    } finally {
      setIsLoading(false);
    }
  };

  const switchDemoRole = (roleType: 'admin' | 'datascientist' | 'viewer') => {
    const roleProfiles: Record<'admin' | 'datascientist' | 'viewer', UserDTO> = {
      admin: {
        id: 'usr-admin-sec',
        email: 'admin@ragtime.fr',
        name: 'Admin Sécurité',
        tenant_id: user?.tenant_id || 'ten-prod-001',
        roles: ['owner', 'admin'],
      },
      datascientist: {
        id: 'usr-lead-ds',
        email: 'datascientist@ragtime.fr',
        name: 'Lead Data Scientist',
        tenant_id: user?.tenant_id || 'ten-prod-001',
        roles: ['admin', 'member'],
      },
      viewer: {
        id: 'usr-viewer-only',
        email: 'lecteur@ragtime.fr',
        name: 'Lecteur Seul (Viewer)',
        tenant_id: user?.tenant_id || 'ten-prod-001',
        roles: ['viewer'],
      },
    };

    const newProfile = roleProfiles[roleType];
    setUser(newProfile);
    try {
      sessionStorage.setItem('ragtime_user_session', JSON.stringify(newProfile));
    } catch {
      // Ignore
    }
  };

  const logout = () => {
    defaultApiClient.logout?.().catch(() => undefined);
    setUser(null);
    try {
      sessionStorage.removeItem('ragtime_user_session');
    } catch {
      // Ignore
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        isAuthenticated: !!user,
        isLoading,
        login,
        logout,
        switchDemoRole,
        authError,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth doit être utilisé à l\'intérieur de AuthProvider');
  }
  return context;
};
