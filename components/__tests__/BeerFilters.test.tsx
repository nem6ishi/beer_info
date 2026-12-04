import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import BeerFilters from '../BeerFilters';

describe('BeerFilters Unit Tests', () => {
    const mockTempFilters = {
        min_abv: '',
        max_abv: '',
        min_ibu: '',
        max_ibu: '',
        min_rating: '',
        stock_filter: 'in_stock',
        product_type: '',
        untappd_status: '',
        days: '',
        only_sale: ''
    };

    const defaultProps = {
        shop: '',
        shopCounts: { 'BeerVolta': 10 },
        brewery_filter: '',
        style_filter: '',
        sort: 'newest',
        limit: '20',
        isFilterOpen: false,
        activeFilterCount: 0,
        tempFilters: mockTempFilters,
        availableBreweries: [{ name: 'Shiga Kogen Beer', flag: '🇯🇵' }],
        availableStyles: ['IPA - New England / Hazy'],
        onMultiSelectChange: vi.fn(),
        onSortChange: vi.fn(),
        onLimitChange: vi.fn(),
        onToggleFilter: vi.fn(),
        onReset: vi.fn(),
        onFilterChange: vi.fn(),
        viewMode: 'individual' as const,
        onViewModeChange: vi.fn(),
        onRefresh: vi.fn()
    };

    it('should trigger onViewModeChange when clicking Grouped / Individual view buttons', () => {
        const handleViewModeChange = vi.fn();
        render(<BeerFilters {...defaultProps} onViewModeChange={handleViewModeChange} />);
        
        fireEvent.click(screen.getByText('Grouped'));
        expect(handleViewModeChange).toHaveBeenCalledWith('grouped');
    });

    it('should trigger onFilterChange when clicking New arrivals toggle (e.g. 24h)', () => {
        const handleFilterChange = vi.fn();
        render(<BeerFilters {...defaultProps} onFilterChange={handleFilterChange} />);

        fireEvent.click(screen.getByText('24h'));
        expect(handleFilterChange).toHaveBeenCalledWith('days', '1');
    });

    it('should trigger onFilterChange when clicking Sale toggle (🔥 セール品)', () => {
        const handleFilterChange = vi.fn();
        render(<BeerFilters {...defaultProps} onFilterChange={handleFilterChange} />);

        fireEvent.click(screen.getByText('🔥 セール品'));
        expect(handleFilterChange).toHaveBeenCalledWith('only_sale', '1');
    });

    it('should show active filter badge on Toggle Filter button when activeFilterCount > 0', () => {
        render(<BeerFilters {...defaultProps} activeFilterCount={3} />);
        expect(screen.getByText('3')).toBeDefined();
    });

    it('should call onToggleFilter when clicking Detailed Filters button', () => {
        const handleToggle = vi.fn();
        render(<BeerFilters {...defaultProps} onToggleFilter={handleToggle} />);

        fireEvent.click(screen.getByText(/Detailed Filters/));
        expect(handleToggle).toHaveBeenCalled();
    });

    it('should render store quick select buttons and handle clicks correctly', () => {
        const handleMultiSelectChange = vi.fn();
        render(<BeerFilters {...defaultProps} shopCounts={{ 'BeerVolta': 10, 'CraftBeerOnline': 5 }} onMultiSelectChange={handleMultiSelectChange} />);

        // Check buttons are rendered
        expect(screen.getByText('全ストア (15)')).toBeDefined();
        expect(screen.getByText('BeerVolta (10)')).toBeDefined();
        expect(screen.getByText('CraftBeerOnline (5)')).toBeDefined();

        // Click individual store
        fireEvent.click(screen.getByText('BeerVolta (10)'));
        expect(handleMultiSelectChange).toHaveBeenCalledWith('shop', ['BeerVolta']);

        // Click All Stores
        fireEvent.click(screen.getByText('全ストア (15)'));
        expect(handleMultiSelectChange).toHaveBeenCalledWith('shop', []);
    });

    it('should render country dropdown and call onMultiSelectChange when selecting a country', () => {
        const handleMultiSelectChange = vi.fn();
        render(
            <BeerFilters
                {...defaultProps}
                availableCountries={[
                    { name: 'Japan', flag: '🇯🇵', count: 50, searchStr: '日本 JP' },
                    { name: 'United States', flag: '🇺🇸', count: 30, searchStr: 'アメリカ USA' }
                ]}
                onMultiSelectChange={handleMultiSelectChange}
            />
        );

        fireEvent.click(screen.getByText('Select Countries'));
        fireEvent.click(screen.getByText('Japan (50)'));
        expect(handleMultiSelectChange).toHaveBeenCalledWith('country_filter', ['Japan']);
    });
});
