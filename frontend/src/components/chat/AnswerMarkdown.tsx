import Markdown from 'react-markdown';
import type { Source } from '../../types';

type Node = { type: string; value?: string; url?: string; children?: Node[] };
const citationPattern = /\[\s*(?:số\s+)?(\d+)\s*\]/giu;

function linkCitations(node: Node, citations: Set<number>) {
  if (!node.children || ['link', 'linkReference', 'code', 'inlineCode'].includes(node.type)) return;
  node.children = node.children.flatMap(child => {
    if (child.type !== 'text' || !child.value) {
      linkCitations(child, citations);
      return [child];
    }
    const content = child.value;
    const parts: Node[] = [];
    let start = 0;
    for (const match of content.matchAll(citationPattern)) {
      const number = Number(match[1]);
      if (!citations.has(number)) continue;
      if (match.index > start) parts.push({ type: 'text', value: content.slice(start, match.index) });
      parts.push({ type: 'link', url: `#citation-${number}`,
        children: [{ type: 'text', value: match[0] }] });
      start = match.index + match[0].length;
    }
    if (!parts.length) return [child];
    if (start < content.length) parts.push({ type: 'text', value: content.slice(start) });
    return parts;
  });
}

export default function AnswerMarkdown({ content, sources, open }: {
  content: string; sources: Source[]; open: (source: Source) => void;
}) {
  const byNumber = new Map(sources.map(source => [source.citation, source]));
  return <Markdown skipHtml disallowedElements={['img']}
    remarkPlugins={[() => (tree: Node) => linkCitations(tree, new Set(byNumber.keys()))]}
    components={{ a: ({ href, children }) => {
      const number = /^#citation-(\d+)$/.exec(href || '');
      const source = number ? byNumber.get(Number(number[1])) : undefined;
      return source ? <button type="button" className="inline-citation" aria-label={`Mở nguồn ${source.citation}`}
        onClick={() => open(source)}>{children}</button> : <a href={href}>{children}</a>;
    } }}>{content}</Markdown>;
}
