import { Navigate, Route, Routes } from "react-router-dom";
import "./App.css";

import Layout from "./components/Layout";
import Cart from "./pages/Cart";
import Dashboard from "./pages/Dashboard";
import Home from "./pages/Home";
import Jewelry from "./pages/Jewelry";
import Login from "./pages/Login";
import NotFound from "./pages/NotFound";
import Profile from "./pages/Profile";
import PersonalizedTryOn from "./pages/PersonalizedTryOn";
import Recommendations from "./pages/Recommendations";
import Signup from "./pages/Signup";
import UploadImage from "./pages/UploadImage";
import VirtualTryOn from "./pages/VirtualTryOn";

function App() {
  return (
    <div className="app-bg">
      <Layout>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/jewelry" element={<Jewelry />} />
          <Route path="/login" element={<Login />} />
          <Route path="/signup" element={<Signup />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/upload-image" element={<UploadImage />} />
          <Route path="/recommendations" element={<Recommendations />} />
          <Route path="/personalized" element={<PersonalizedTryOn />} />
          <Route path="/virtual-try-on" element={<VirtualTryOn />} />
          <Route path="/cart" element={<Cart />} />
          <Route path="/profile" element={<Profile />} />
          <Route path="/home" element={<Navigate to="/" replace />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </Layout>
    </div>
  );
}

export default App;
