import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import Protected from "./components/Protected";
import { AuthProvider } from "./context/AuthContext";
import ActionItems from "./pages/ActionItems";
import Alerts from "./pages/Alerts";
import Dashboard from "./pages/Dashboard";
import GitHubIntegration from "./pages/GitHubIntegration";
import HistoryPage from "./pages/HistoryPage";
import JiraIntegration from "./pages/JiraIntegration";
import Login from "./pages/Login";
import MeetingAnalysis from "./pages/MeetingAnalysis";
import Meetings from "./pages/Meetings";
import MeetingTranscript from "./pages/MeetingTranscript";
import MeetingUpload from "./pages/MeetingUpload";
import NotFound from "./pages/NotFound";
import ProjectDetail from "./pages/ProjectDetail";
import Projects from "./pages/Projects";
import ReviewQueue from "./pages/ReviewQueue";
import Risks from "./pages/Risks";
import ScopeChanges from "./pages/ScopeChanges";
import SettingsPage from "./pages/SettingsPage";
import Team from "./pages/Team";

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route
            element={
              <Protected>
                <Layout />
              </Protected>
            }
          >
            <Route index element={<Navigate to="/dashboard" replace />} />
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/projects" element={<Projects />} />
            <Route path="/projects/:id" element={<ProjectDetail />} />
            <Route path="/meetings" element={<Meetings />} />
            <Route path="/meetings/upload" element={<MeetingUpload />} />
            <Route path="/meetings/:id" element={<MeetingTranscript />} />
            <Route path="/meetings/:id/analysis" element={<MeetingAnalysis />} />
            <Route path="/action-items" element={<ActionItems />} />
            <Route path="/risks" element={<Risks />} />
            <Route path="/scope-changes" element={<ScopeChanges />} />
            <Route path="/review-queue" element={<ReviewQueue />} />
            <Route path="/integrations/jira" element={<JiraIntegration />} />
            <Route path="/integrations/github" element={<GitHubIntegration />} />
            <Route path="/alerts" element={<Alerts />} />
            <Route path="/history" element={<HistoryPage />} />
            <Route path="/team" element={<Team />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}
