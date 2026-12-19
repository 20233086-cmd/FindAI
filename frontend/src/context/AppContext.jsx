import { createContext, useContext, useEffect, useMemo, useState } from 'react';
import { api } from '../api';
import { useAsync } from '../utils/useAsync';

const Ctx = createContext(null);

export function AppProvider({ children }) {
  const catalog = useAsync(() => api.catalog.danhMuc(), []);
  const standards = useAsync(() => api.standards.list(), []);
  const health = useAsync(() => api.catalog.health(), []);
  const [maDn, setMaDn] = useState('');
  const [ky, setKy] = useState('');
  const [chuanMuc, setChuanMuc] = useState('VAS');
  const [theme, setTheme] = useState(() => {
    try { return localStorage.getItem('finai-theme') || 'dark'; } catch { return 'dark'; }
  });

  const danhMuc = catalog.data || {};
  const dsDn = Object.keys(danhMuc).sort();
  const dsKy = useMemo(() => [...(danhMuc[maDn] || [])].sort((a, b) => b - a), [danhMuc, maDn]);

  useEffect(() => { if (!maDn && dsDn.length) setMaDn(dsDn[0]); }, [dsDn, maDn]);
  useEffect(() => { if (dsKy.length && !dsKy.includes(Number(ky))) setKy(dsKy[0]); }, [dsKy, ky]);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem('finai-theme', theme); } catch { /* bỏ qua */ }
  }, [theme]);

  const value = {
    danhMuc, dsDn, dsKy, maDn, setMaDn, ky: ky === '' ? '' : Number(ky), setKy,
    chuanMuc, setChuanMuc, standards: standards.data || [], health, theme, setTheme,
    catalogState: catalog, reloadCatalog: catalog.reload,
    thamSo: maDn && ky !== '' ? { ma_dn: maDn, ky: Number(ky) } : null,
  };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useApp() {
  return useContext(Ctx);
}
