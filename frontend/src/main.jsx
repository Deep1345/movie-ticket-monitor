import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router";

import { AuthProvider, RequireAuth } from "./auth.jsx";
import Layout from "./components/Layout.jsx";
import AccountPage from "./pages/AccountPage.jsx";
import AlertsPage from "./pages/AlertsPage.jsx";
import CityMovies from "./pages/CityMovies.jsx";
import CityPicker from "./pages/CityPicker.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import ManagePage from "./pages/ManagePage.jsx";
import MovieShowtimes from "./pages/MovieShowtimes.jsx";
import NotFound from "./pages/NotFound.jsx";
import RegisterPage from "./pages/RegisterPage.jsx";
import TheatrePage from "./pages/TheatrePage.jsx";
import WatchlistsPage from "./pages/WatchlistsPage.jsx";
import "./styles.css";

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<CityPicker />} />
            <Route path="cities/:slug" element={<CityMovies />} />
            <Route path="movies/:id" element={<MovieShowtimes />} />
            <Route path="theatres/:id" element={<TheatrePage />} />
            <Route path="login" element={<LoginPage />} />
            <Route path="register" element={<RegisterPage />} />
            <Route
              path="account"
              element={
                <RequireAuth>
                  <AccountPage />
                </RequireAuth>
              }
            />
            <Route
              path="watchlists"
              element={
                <RequireAuth>
                  <WatchlistsPage />
                </RequireAuth>
              }
            />
            <Route
              path="alerts"
              element={
                <RequireAuth>
                  <AlertsPage />
                </RequireAuth>
              }
            />
            <Route
              path="manage"
              element={
                <RequireAuth>
                  <ManagePage />
                </RequireAuth>
              }
            />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  </StrictMode>,
);
