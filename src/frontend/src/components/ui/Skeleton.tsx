
interface SkeletonProps {
  width?: string;
  height?: string;
  rounded?: boolean;
  className?: string;
}

export function Skeleton({
  width = "100%",
  height = "20px",
  rounded = true,
  className = "",
}: SkeletonProps) {
  return (
    <div
      aria-hidden="true"
      className={`animate-pulse bg-gray-200 ${
        rounded ? "rounded-lg" : ""
      } ${className}`}
      style={{ width, height }}
    />
  );
}
