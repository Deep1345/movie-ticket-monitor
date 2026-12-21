import { Link } from "react-router";

import { AlertCircleIcon } from "../components/Icons.jsx";
import { Empty } from "../components/Status.jsx";

export default function NotFound() {
  return (
    <Empty icon={AlertCircleIcon} title="Page not found">
      The page you requested doesn't exist. <Link to="/">Go to the home page</Link>
    </Empty>
  );
}
