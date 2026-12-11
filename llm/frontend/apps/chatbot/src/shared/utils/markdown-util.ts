import first from 'lodash/first';
import last from 'lodash/last';

const MD_BLOCK_PATTERN = /^(\s*(?:[-*+]|\d+[.)]|#{1,6}))\s/;

export const reorgMarkdownBlock = (acc: string, delta: string): [string, string] => {
  if (!acc || !delta) {
    return [acc, delta];
  }

  const accLines = acc.replace(/\r\n/g, '\n').split('\n');
  const deltaLines = delta.replace(/\r\n/g, '\n').split('\n');

  const lastAccLine = last(accLines) ?? '';
  const firstDeltaLine = first(deltaLines) ?? '';

  const combined = lastAccLine + firstDeltaLine;

  if (MD_BLOCK_PATTERN.test(combined) && !MD_BLOCK_PATTERN.test(lastAccLine)) {
    const matched = combined.match(MD_BLOCK_PATTERN)?.[0];

    if (matched) {
      accLines[accLines.length - 1] = matched;
      deltaLines[0] = combined.slice(matched.length);
    }
  }

  return [accLines.join('\n'), deltaLines.join('\n')];
};
