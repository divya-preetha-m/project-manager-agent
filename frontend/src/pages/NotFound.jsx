import { ArrowLeft } from "lucide-react";
import { Link } from "react-router-dom";

export default function NotFound() {
  return (
    <div className="grid min-h-[60vh] place-items-center text-center">
      <div>
        <p className="text-5xl font-semibold text-ink-300">404</p>
        <h1 className="mt-3 text-lg font-semibold text-ink-900">Page not found</h1>
        <p className="mt-1 text-sm text-ink-500">The page you are looking for does not exist.</p>
        <Link to="/dashboard" className="btn-secondary mt-5">
          <ArrowLeft size={15} /> Back to dashboard
        </Link>
      </div>
    </div>
  );
}
