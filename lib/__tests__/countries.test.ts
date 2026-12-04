import { describe, it, expect } from 'vitest';
import {
    extractCountry,
    getCountryFlag,
    getCountryLocationPatterns,
    buildCountryOrFilter
} from '../countries';

describe('lib/countries', () => {
    describe('extractCountry', () => {
        it('extracts countries from standard Untappd location strings', () => {
            expect(extractCountry('Tokyo, Japan')?.name).toBe('Japan');
            expect(extractCountry('San Diego, CA United States')?.name).toBe('United States');
            expect(extractCountry('Munich, Bayern Germany')?.name).toBe('Germany');
            expect(extractCountry('Brussels, Belgium')?.name).toBe('Belgium');
            expect(extractCountry('Auckland, New Zealand')?.name).toBe('New Zealand');
        });

        it('normalizes UK constituent countries to United Kingdom', () => {
            expect(extractCountry('London, Greater London England')?.name).toBe('United Kingdom');
            expect(extractCountry('Edinburgh, Scotland')?.name).toBe('United Kingdom');
            expect(extractCountry('Cardiff, Wales')?.name).toBe('United Kingdom');
            expect(extractCountry('Belfast, Northern Ireland')?.name).toBe('United Kingdom');
            expect(extractCountry('London, United Kingdom')?.name).toBe('United Kingdom');
        });

        it('does not misclassify regions containing another country name', () => {
            expect(extractCountry('Sydney, New South Wales Australia')?.name).toBe('Australia');
            expect(extractCountry('Boston, New England United States')?.name).toBe('United States');
            expect(extractCountry('Indianapolis, Indiana United States')?.name).toBe('United States');
        });

        it('normalizes South Korea and Czech Republic aliases', () => {
            expect(extractCountry('Seoul, South Korea')?.name).toBe('South Korea');
            expect(extractCountry('Busan, Republic of Korea')?.name).toBe('South Korea');
            expect(extractCountry('Prague, Czechia')?.name).toBe('Czech Republic');
            expect(extractCountry('Pilsen, Czech Republic')?.name).toBe('Czech Republic');
        });

        it('returns null for null, empty, or unknown locations', () => {
            expect(extractCountry(null)).toBeNull();
            expect(extractCountry('')).toBeNull();
            expect(extractCountry('Unknown Country')).toBeNull();
        });
    });

    describe('getCountryFlag', () => {
        it('returns the flag emoji or default white flag', () => {
            expect(getCountryFlag('Tokyo, Japan')).toBe('🇯🇵');
            expect(getCountryFlag('London, England')).toBe('🇬🇧');
            expect(getCountryFlag(null)).toBe('🏳️');
            expect(getCountryFlag('Unknown Country')).toBe('🏳️');
        });
    });

    describe('getCountryLocationPatterns & buildCountryOrFilter', () => {
        it('expands canonical country names to SQL suffix ILIKE patterns', () => {
            expect(getCountryLocationPatterns(['Japan'])).toEqual(['%Japan']);
            expect(getCountryLocationPatterns(['United Kingdom'])).toEqual([
                '%United Kingdom',
                '%England',
                '%Scotland',
                '%Wales',
                '%Northern Ireland',
                '%UK'
            ]);
        });

        it('builds PostgREST OR filter for multiple countries', () => {
            expect(buildCountryOrFilter(['Japan', 'Germany'])).toBe(
                'brewery_location.ilike.%Japan,brewery_location.ilike.%Germany'
            );
        });

        it('sanitizes PostgREST delimiters for unknown country names', () => {
            expect(buildCountryOrFilter(['Custom, (Country)'])).toBe(
                'brewery_location.ilike.%Custom Country'
            );
        });

        it('returns null for empty list', () => {
            expect(buildCountryOrFilter([])).toBeNull();
        });
    });
});
