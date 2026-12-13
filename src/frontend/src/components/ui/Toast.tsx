
import { useEffect } from "react";

export type ToastType = "success" | "error" | "info";

interface ToastProps {
  message: string;
  type?: ToastType;
  onClose: () => void;
}

export function Toast({
  message,
  type = "info",
  onClose,
}: ToastProps) {
  useEffect(() => {
    const timer = window.setTimeout(onClose, 3000);

    return () => window.clearTimeout(timer);
  }, [onClose]);

  const styles: Record<ToastType, string> = {
    success: "bg-green-600",
    error: "bg-red-600",
    info: "bg-blue-600",
  };

  return (
    <div
      role="status"
      className={`fixed right-5 top-5 z-[60] rounded-lg px-5 py-3 text-white shadow-lg ${styles[type]}`}
    >
      <div className="flex items-center gap-4">
        <span>{message}</span>

        <button
          type="button"
          onClick={onClose}
          aria-label="Close notification"
        >
          ✕
        </button>
      </div>
    </div>
  );
}
