
import type { HTMLAttributes, ReactNode } from "react";

interface CardProps extends Omit<HTMLAttributes<HTMLDivElement>, "title"> {
  children: ReactNode;
  title?: ReactNode;
}

export function Card({
  children,
  title,
  className = "",
  ...props
}: CardProps) {
  return (
    <div
      className={`rounded-xl border border-gray-200 bg-white p-5 shadow-sm ${className}`}
      {...props}
    >
      {title && (
        <h2 className="mb-4 text-lg font-semibold text-gray-900">
          {title}
        </h2>
      )}

      {children}
    </div>
  );
}
