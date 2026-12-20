import { ApiError } from "../api.js";

// Turns an API error into { fieldName: ["message", ...], _form: ["message", ...] } for a form.
// Field problems show under their inputs; anything else (wrong password, CSRF, throttling)
// shows once at the top of the form.
export function errorsFrom(error) {
  if (!(error instanceof ApiError)) return { _form: ["Network error. Is the backend running?"] };
  const hasFieldErrors = Object.keys(error.fields).length > 0;
  return { ...error.fields, _form: hasFieldErrors ? [] : [error.message] };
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
