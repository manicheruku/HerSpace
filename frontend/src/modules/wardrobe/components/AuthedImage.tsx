import type { JSX } from "react";
import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { fetchImageBlob } from "@/modules/wardrobe/services/wardrobe.api";

/**
 * Wardrobe photos are private, so `<img src>` can't carry the bearer token.
 * This fetches the bytes with the auth header, caches them, and shows an object URL.
 */
function useBlobUrl(path: string | null) {
  const query = useQuery({
    queryKey: ["wardrobe-img", path],
    queryFn: () => fetchImageBlob(path as string),
    enabled: path !== null,
    staleTime: Infinity,
    gcTime: 10 * 60_000,
    retry: 1,
  });
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!query.data) {
      setUrl(null);
      return;
    }
    const next = URL.createObjectURL(query.data);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [query.data]);
  return { url, isError: query.isError };
}

export interface AuthedImageProps {
  path: string;
  alt: string;
  className?: string;
  /** How the picture sits inside its box. Garments use "contain" so nothing is cropped. */
  fit?: "contain" | "cover";
}

export function AuthedImage({ path, alt, className = "", fit = "contain" }: AuthedImageProps): JSX.Element {
  const { url, isError } = useBlobUrl(path);
  if (isError) {
    return (
      <div className={`flex items-center justify-center bg-paper-deep/60 text-xs text-ink-500 ${className}`} role="img" aria-label={alt}>
        Photo unavailable
      </div>
    );
  }
  if (!url) {
    return <div className={`animate-pulse bg-paper-deep/70 ${className}`} aria-hidden="true" />;
  }
  return (
    <img
      src={url}
      alt={alt}
      draggable={false}
      className={`${fit === "cover" ? "object-cover" : "object-contain"} ${className}`}
    />
  );
}
