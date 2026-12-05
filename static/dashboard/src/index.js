import React from 'react';
import ReactDOM from 'react-dom/client';
import MetricsDashboard from './MetricsDashboard';

const container = document.getElementById('root');
const root = ReactDOM.createRoot(container);

root.render(
  <React.StrictMode>
    <MetricsDashboard />
  </React.StrictMode>
);