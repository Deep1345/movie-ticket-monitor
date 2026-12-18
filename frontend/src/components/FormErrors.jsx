import { ApiError } from "../api.js";

// Turns an API error into { fieldName: ["message", ...], _form: ["message", ...] }.
export function errorsFrom(error) {
  if (!(error instanceof ApiError)) return { _form: ["Network error. Is the backend running?"] };
  const body = error.body || {};
  if (error.status === 400 && typeof body === "object") {
    const { non_field_errors, detail, ...fields } = body;
    return { ...fields, _form: [...(non_field_errors || []), ...(detail ? [detail] : [])] };
  }
  return { _form: [body.detail || error.message] };
}

export function FieldErrors({ messages }) {
  if (!messages?.length) return null;
  return (
    <ul className="field-errors">
      {messages.map((message) => (
        <li key={message}>{message}</li>
      ))}
    </ul>
  );
}
