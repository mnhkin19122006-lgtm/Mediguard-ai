import React from 'react';
import { createRoot } from 'react-dom/client';
import { getAppInfo } from 'zmp-sdk/apis';
import App from './App.jsx';
import './style.css';
import appConfig from '../app-config.json';

window.APP_CONFIG = appConfig;
try {
  Promise.resolve(getAppInfo({})).catch(() => {}); // Browser preview may not have the Zalo bridge.
} catch { /* Browser preview without Zalo bridge. */ }
createRoot(document.getElementById('app')).render(<App />);
