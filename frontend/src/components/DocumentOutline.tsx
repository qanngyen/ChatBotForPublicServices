export type OutlineEntry = {
  id: number;
  title: string;
  first: number;
  last: number;
  page: number | null;
  children: OutlineEntry[];
};

export default function DocumentOutline({ entries, documentId, selected, onSelect }: {
  entries: OutlineEntry[];
  documentId: string;
  selected?: OutlineEntry | null;
  onSelect?: (entry: OutlineEntry) => void;
}) {
  return <ul className="document-outline">{entries.map(entry => {
    const link = <a href={`/documents/${documentId}?view=chunks&region=${entry.id}`}
      target={onSelect ? undefined : '_blank'} rel="noreferrer" aria-current={selected?.id === entry.id ? 'true' : undefined}
      onClick={onSelect ? event => {
        if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        onSelect(entry);
      } : undefined}>
      <strong>{entry.title}</strong>
      <span className="muted small">
        Đoạn {entry.first + 1}{entry.last > entry.first && `–${entry.last + 1}`}
        {entry.page != null && ` · Từ trang ${entry.page}`}
      </span>
    </a>;
    return <li key={entry.id}>{entry.children.length ? <details open={selected
      && entry.first <= selected.first && entry.last >= selected.last ? true : undefined}>
      <summary>{link}</summary>
      <DocumentOutline entries={entry.children} documentId={documentId} selected={selected} onSelect={onSelect} />
    </details> : link}</li>;
  })}</ul>;
}
