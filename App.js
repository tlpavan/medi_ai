import React, { useState, useEffect } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import Navbar from './components/Navbar';
import Dashboard from './components/Dashboard';
import EmergencySOS from './components/EmergencySOS';
import DoctorPortal from './components/DoctorPortal';
import PatientProfile from './components/PatientProfile';
import HospitalMap from './components/HospitalMap';
import Login from './components/Login';

export default function App() {
  const [user, setUser] = useState(() => {
    const u = localStorage.getItem('user');
    return u ? JSON.parse(u) : null;
  });

  const login = (userData, token) => {
    localStorage.setItem('token', token);
    localStorage.setItem('user', JSON.stringify(userData));
    setUser(userData);
  };

  const logout = () => {
    localStorage.removeItem('token');
    localStorage.removeItem('user');
    setUser(null);
  };

  if (!user) return <Login onLogin={login} />;

  return (
    <BrowserRouter>
      <div style={{ display: 'flex', minHeight: '100vh' }}>
        <Navbar user={user} onLogout={logout} />
        <main style={{ flex: 1, marginLeft: '240px', padding: '32px', maxWidth: 'calc(100vw - 240px)' }}>
          <Routes>
            <Route path="/" element={<Dashboard user={user} />} />
            <Route path="/sos" element={<EmergencySOS user={user} />} />
            <Route path="/profile" element={<PatientProfile user={user} />} />
            <Route path="/hospitals" element={<HospitalMap />} />
            <Route path="/doctor" element={user.role === 'doctor' ? <DoctorPortal /> : <Navigate to="/" />} />
            <Route path="*" element={<Navigate to="/" />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  );
}