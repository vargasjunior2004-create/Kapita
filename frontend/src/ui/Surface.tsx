import { ElementType, ReactNode } from 'react';

export function Surface({
  as: Tag = 'div',
  kicker,
  title,
  actions,
  className = '',
  headingLevel = 3,
  children,
  ...props
}: {
  as?: ElementType;
  kicker?: ReactNode;
  title?: ReactNode;
  actions?: ReactNode;
  className?: string;
  headingLevel?: 2 | 3 | 4;
  children: ReactNode;
  [key: string]: unknown;
}) {
  const Heading = `h${headingLevel}` as 'h2' | 'h3' | 'h4';
  return (
    <Tag className={`surface ${className}`.trim()} {...props}>
      {(kicker || title || actions) && (
        <div className={`surface-heading${actions ? ' surface-heading-row' : ''}`}>
          <div>
            {kicker && <span className="eyebrow-index">{kicker}</span>}
            {title && <Heading>{title}</Heading>}
          </div>
          {actions}
        </div>
      )}
      {children}
    </Tag>
  );
}
