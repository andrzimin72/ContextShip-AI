import React from 'react';
import ReactDOM from 'react-dom/client';

// Import the main App component we built earlier
import App from './index.jsx'; 

// Find the 'root' div in public/index.html
const container = document.getElementById('root');

// Create a React 18 root
const root = ReactDOM.createRoot(container);

// Render the App, wrapped in StrictMode for development best practices
root.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);