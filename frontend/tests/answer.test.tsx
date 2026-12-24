import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';
import { Answer } from '../src/components/Answer';

afterEach(cleanup);
it('shows headings, lists and emphasis', () => {
  render(<Answer content={'## Steps\n1. **Mix**\n2. Wait\n\n- one\n- two'} />);
  expect(screen.getByRole('heading').textContent).toBe('Steps');
  expect(screen.getAllByRole('list')).toHaveLength(2);
  expect(screen.getByText('Mix').tagName).toBe('STRONG');
});
it('never turns text into markup or unsafe links', () => {
  const { container } = render(<Answer content={'<img src=x onerror=alert(1)> [R1] [R9]'} links={[{ ref: 'R1', url: 'javascript:alert(1)', label: 'Bad' }]} />);
  expect(container.querySelector('img')).toBeNull();
  expect(container.querySelector('a')?.getAttribute('href')).toBeNull();
  expect(container.textContent).toContain('[R9]');
});
