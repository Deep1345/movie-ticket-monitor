import { Link } from "react-router";

import { Empty } from "../components/Status.jsx";

export default function NotFound() {
  return (
    <Empty icon="🎬" title="This scene was cut">
      The page you're looking for doesn't exist. <Link to="/">Back to cities</Link>
    </Empty>
  );
}
