import type { AnchorHTMLAttributes } from 'react';

/** 외부 링크는 새 탭 + rel="noopener noreferrer" (README 15). */
export function ExternalLink(props: AnchorHTMLAttributes<HTMLAnchorElement>) {
  return <a target="_blank" rel="noopener noreferrer" {...props} />;
}
