import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { formatCurrency, formatShortDate } from '../utils/format';
import { EmptyState, StatCard } from '../components/ui/Common';
import { Wallet } from 'lucide-react';

describe('format utils', () => {
  it('formats USD currency cleanly', () => {
    expect(formatCurrency(1234.5, 'USD')).toBe('$1,234.50');
  });

  it('formats ISO dates cleanly', () => {
    expect(formatShortDate('2026-03-15')).toContain('2026');
  });
});

describe('common UI components', () => {
  it('renders StatCard with label and value', () => {
    render(<StatCard label="Total Balance" value="$2,500.00" icon={Wallet} />);
    expect(screen.getByText('Total Balance')).toBeInTheDocument();
    expect(screen.getByText('$2,500.00')).toBeInTheDocument();
  });

  it('renders EmptyState title and description', () => {
    render(<EmptyState title="No items" description="Add your first record." />);
    expect(screen.getByText('No items')).toBeInTheDocument();
    expect(screen.getByText('Add your first record.')).toBeInTheDocument();
  });
});
