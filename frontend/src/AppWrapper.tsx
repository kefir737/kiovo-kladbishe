import { useEffect, useRef } from 'react';
import { BrowserRouter, Routes, Route, useLocation } from 'react-router-dom';
import { ContentProvider } from './context/ContentContext';
import App from './App';
import { AdminPanel } from './components/admin/AdminPanel';
import './index.css';

const METRIKA_ID = 114973351;

function MetrikaHits() {
  const location = useLocation();
  const isFirst = useRef(true);

  useEffect(() => {
    if (isFirst.current) {
      isFirst.current = false;
      return;
    }

    const ym = (window as Window & { ym?: (...args: unknown[]) => void }).ym;
    if (typeof ym !== 'function') return;

    ym(METRIKA_ID, 'hit', window.location.href, {
      title: document.title,
      referer: document.referrer,
    });
  }, [location.pathname, location.search]);

  return null;
}

function Root() {
  return (
    <BrowserRouter>
      <MetrikaHits />
      <Routes>
        <Route path="/" element={<ContentProvider><App /></ContentProvider>} />
        <Route path="/admin" element={<AdminPanel />} />
      </Routes>
    </BrowserRouter>
  );
}

export default Root;
