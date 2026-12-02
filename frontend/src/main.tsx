import React from 'react';
import ReactDOM from 'react-dom/client';
import './styles.css';
if (import.meta.env.VITE_DATA_MODE && !['demo', 'connected'].includes(import.meta.env.VITE_DATA_MODE)) throw new Error('Invalid VITE_DATA_MODE');
// Vite eliminates the unused entry and its fixtures from each production build.
const { default: App } = import.meta.env.VITE_DATA_MODE === 'connected'
  ? await import('./ConnectedApp') : await import('./App');
ReactDOM.createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>);
