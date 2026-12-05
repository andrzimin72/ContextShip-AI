import React from 'react';
import ReactDOM from 'react-dom/client';
import AnalyticsDashboard from './AnalyticsDashboard';

const container = document.getElementById('root');
const root = ReactDOM.createRoot(container);

root.render(
  <React.StrictMode>
    <AnalyticsDashboard />
  </React.StrictMode>
);