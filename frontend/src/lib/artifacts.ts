/** Study views made in the browser from a learner's own notes, using their sentences and most telling words. */
export type ViewType = 'mind_map' | 'flashcards' | 'summary' | 'knowledge_graph';
export const VIEWS: [ViewType, string][] = [['mind_map', 'Mind map'], ['flashcards', 'Flashcards'], ['summary', 'Summary'], ['knowledge_graph', 'Links between ideas']];

const COMMON = new Set('about after also because been before being between both could does each either from have here into just like many more most much only other over same should some such than that their them then there these they this those through under very were what when where which while will with would your'.split(' '));

export const sentences = (text: string) => text.trim().split(/(?<=[.!?])\s+|\n+/).map(line => line.trim()).filter(Boolean);
/** The words that come up most, the earliest first when they are equal. */
export function terms(text: string, most = 8): string[] {
  const seen = new Map<string, number>();
  for (const word of text.toLowerCase().match(/\p{L}[\p{L}'-]{3,}/gu) || []) if (!COMMON.has(word)) seen.set(word, (seen.get(word) || 0) + 1);
  return [...seen].sort((a, b) => b[1] - a[1]).slice(0, most).map(([word]) => word);
}
const mentions = (line: string, term: string) => line.toLowerCase().includes(term);
const escape = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

export function makeView(type: ViewType, topic: string, source: string): any {
  const lines = sentences(source || topic);
  const words = terms(source || topic);
  if (type === 'summary') return { title: topic, points: lines.slice(0, 5), key_terms: words, check_yourself: `Can you explain how ${words.slice(0, 2).join(' and ') || topic} fit together without looking?` };
  if (type === 'flashcards') {
    const used = new Set<string>();
    const cards = lines.slice(0, 12).flatMap(line => {
      const term = words.find(word => !used.has(word) && mentions(line, word)) || words.find(word => mentions(line, word));
      if (!term) return [];
      used.add(term);
      return [{ front: line.replace(new RegExp(`(?<!\\p{L})${escape(term)}\\p{L}*`, 'giu'), '_____'), back: line, answer: term }];
    });
    return { cards: cards.length ? cards : [{ front: `What is ${topic}?`, back: 'Write your own answer, then check it against your notes.', answer: '' }] };
  }
  if (type === 'knowledge_graph') {
    const nodes = [topic, ...words].map((label, id) => ({ id: String(id), label }));
    return { nodes, edges: nodes.slice(1).map(node => ({ from: '0', to: node.id, label: lines.find(line => mentions(line, node.label)) || '' })) };
  }
  return { root: topic, branches: words.slice(0, 6).map(label => ({ label, children: lines.filter(line => mentions(line, label)).slice(0, 2) })) };
}
