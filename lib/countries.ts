export interface CountryDefinition {
    name: string;
    flag: string;
    aliases: string[];
    searchTerms: string;
}

export const COUNTRY_DEFINITIONS: CountryDefinition[] = [
    { name: 'Japan', flag: '🇯🇵', aliases: ['Japan'], searchTerms: '日本 にほん ニホン JP' },
    { name: 'United States', flag: '🇺🇸', aliases: ['United States', 'USA'], searchTerms: 'アメリカ 米国 US USA America' },
    { name: 'United Kingdom', flag: '🇬🇧', aliases: ['United Kingdom', 'England', 'Scotland', 'Wales', 'Northern Ireland', 'UK'], searchTerms: 'イギリス 英国 UK England Scotland Wales イングランド スコットランド' },
    { name: 'Germany', flag: '🇩🇪', aliases: ['Germany'], searchTerms: 'ドイツ DE' },
    { name: 'Belgium', flag: '🇧🇪', aliases: ['Belgium'], searchTerms: 'ベルギー BE' },
    { name: 'Canada', flag: '🇨🇦', aliases: ['Canada'], searchTerms: 'カナダ CA' },
    { name: 'Australia', flag: '🇦🇺', aliases: ['Australia'], searchTerms: 'オーストラリア 豪州 AU' },
    { name: 'New Zealand', flag: '🇳🇿', aliases: ['New Zealand'], searchTerms: 'ニュージーランド NZ' },
    { name: 'Denmark', flag: '🇩🇰', aliases: ['Denmark'], searchTerms: 'デンマーク DK' },
    { name: 'Norway', flag: '🇳🇴', aliases: ['Norway'], searchTerms: 'ノルウェー NO' },
    { name: 'Sweden', flag: '🇸🇪', aliases: ['Sweden'], searchTerms: 'スウェーデン SE' },
    { name: 'Finland', flag: '🇫🇮', aliases: ['Finland'], searchTerms: 'フィンランド FI' },
    { name: 'Netherlands', flag: '🇳🇱', aliases: ['Netherlands'], searchTerms: 'オランダ NL Holland' },
    { name: 'France', flag: '🇫🇷', aliases: ['France'], searchTerms: 'フランス FR' },
    { name: 'Italy', flag: '🇮🇹', aliases: ['Italy'], searchTerms: 'イタリア IT' },
    { name: 'Spain', flag: '🇪🇸', aliases: ['Spain'], searchTerms: 'スペイン ES' },
    { name: 'Portugal', flag: '🇵🇹', aliases: ['Portugal'], searchTerms: 'ポルトガル PT' },
    { name: 'Ireland', flag: '🇮🇪', aliases: ['Ireland'], searchTerms: 'アイルランド IE' },
    { name: 'Poland', flag: '🇵🇱', aliases: ['Poland'], searchTerms: 'ポーランド PL' },
    { name: 'Czech Republic', flag: '🇨🇿', aliases: ['Czech Republic', 'Czechia'], searchTerms: 'チェコ CZ Czech' },
    { name: 'Switzerland', flag: '🇨🇭', aliases: ['Switzerland'], searchTerms: 'スイス CH' },
    { name: 'Austria', flag: '🇦🇹', aliases: ['Austria'], searchTerms: 'オーストリア AT' },
    { name: 'Estonia', flag: '🇪🇪', aliases: ['Estonia'], searchTerms: 'エストニア EE' },
    { name: 'Latvia', flag: '🇱🇻', aliases: ['Latvia'], searchTerms: 'ラトビア LV' },
    { name: 'Lithuania', flag: '🇱🇹', aliases: ['Lithuania'], searchTerms: 'リトアニア LT' },
    { name: 'Iceland', flag: '🇮🇸', aliases: ['Iceland'], searchTerms: 'アイスランド IS' },
    { name: 'Hungary', flag: '🇭🇺', aliases: ['Hungary'], searchTerms: 'ハンガリー HU' },
    { name: 'Greece', flag: '🇬🇷', aliases: ['Greece'], searchTerms: 'ギリシャ GR' },
    { name: 'Croatia', flag: '🇭🇷', aliases: ['Croatia'], searchTerms: 'クロアチア HR' },
    { name: 'Romania', flag: '🇷🇴', aliases: ['Romania'], searchTerms: 'ルーマニア RO' },
    { name: 'Slovakia', flag: '🇸🇰', aliases: ['Slovakia'], searchTerms: 'スロバキア SK' },
    { name: 'Slovenia', flag: '🇸🇮', aliases: ['Slovenia'], searchTerms: 'スロベニア SI' },
    { name: 'Ukraine', flag: '🇺🇦', aliases: ['Ukraine'], searchTerms: 'ウクライナ UA' },
    { name: 'Russia', flag: '🇷🇺', aliases: ['Russia'], searchTerms: 'ロシア RU' },
    { name: 'China', flag: '🇨🇳', aliases: ['China'], searchTerms: '中国 CN' },
    { name: 'Hong Kong', flag: '🇭🇰', aliases: ['Hong Kong'], searchTerms: '香港 HK' },
    { name: 'Taiwan', flag: '🇹🇼', aliases: ['Taiwan'], searchTerms: '台湾 TW' },
    { name: 'South Korea', flag: '🇰🇷', aliases: ['South Korea', 'Republic of Korea', 'Korea'], searchTerms: '韓国 KR Korea' },
    { name: 'Thailand', flag: '🇹🇭', aliases: ['Thailand'], searchTerms: 'タイ TH' },
    { name: 'Vietnam', flag: '🇻🇳', aliases: ['Vietnam', 'Viet Nam'], searchTerms: 'ベトナム VN' },
    { name: 'Singapore', flag: '🇸🇬', aliases: ['Singapore'], searchTerms: 'シンガポール SG' },
    { name: 'Philippines', flag: '🇵🇭', aliases: ['Philippines'], searchTerms: 'フィリピン PH' },
    { name: 'India', flag: '🇮🇳', aliases: ['India'], searchTerms: 'インド IN' },
    { name: 'Mexico', flag: '🇲🇽', aliases: ['Mexico'], searchTerms: 'メキシコ MX' },
    { name: 'Brazil', flag: '🇧🇷', aliases: ['Brazil'], searchTerms: 'ブラジル BR' },
    { name: 'Argentina', flag: '🇦🇷', aliases: ['Argentina'], searchTerms: 'アルゼンチン AR' },
    { name: 'Chile', flag: '🇨🇱', aliases: ['Chile'], searchTerms: 'チリ CL' },
    { name: 'Colombia', flag: '🇨🇴', aliases: ['Colombia'], searchTerms: 'コロンビア CO' },
    { name: 'South Africa', flag: '🇿🇦', aliases: ['South Africa'], searchTerms: '南アフリカ ZA' },
];

const COUNTRY_BY_NAME = new Map<string, CountryDefinition>(
    COUNTRY_DEFINITIONS.map((c) => [c.name.toLowerCase(), c])
);

// Flatten aliases sorted by length descending so more specific suffixes (e.g. "Northern Ireland", "New Zealand") match first
const SORTED_ALIAS_ENTRIES = COUNTRY_DEFINITIONS.flatMap((def) =>
    def.aliases.map((alias) => ({ aliasLower: alias.toLowerCase(), def }))
).sort((a, b) => b.aliasLower.length - a.aliasLower.length);

/**
 * Extracts a normalized country definition from an Untappd brewery_location string
 * (e.g. "Tokyo, Japan", "San Diego, CA United States", "London, Greater London England").
 */
export function extractCountry(location: string | null | undefined): CountryDefinition | null {
    if (!location) return null;
    const trimmed = location.trim();
    if (!trimmed) return null;
    const locLower = trimmed.toLowerCase();

    // Pass 1: Suffix match on word boundary (prevents "New South Wales, Australia" matching "Wales")
    for (const { aliasLower, def } of SORTED_ALIAS_ENTRIES) {
        if (locLower === aliasLower) {
            return def;
        }
        if (locLower.endsWith(aliasLower)) {
            const charBefore = locLower[locLower.length - aliasLower.length - 1];
            if (charBefore === ' ' || charBefore === ',' || charBefore === '/') {
                return def;
            }
        }
    }

    // Pass 2: Fallback substring match for legacy/informal location strings (e.g. "America")
    if (locLower.includes('america')) {
        return COUNTRY_BY_NAME.get('united states') || null;
    }

    return null;
}

/**
 * Returns the flag emoji for a brewery location string, or '🏳️' if unknown.
 */
export function getCountryFlag(location: string | null | undefined): string {
    const country = extractCountry(location);
    return country ? country.flag : '🏳️';
}

/**
 * Sanitizes a pattern string so it is safe inside a PostgREST .or() filter clause.
 */
function sanitizePostgrestPattern(value: string): string {
    return value.replace(/[,()]/g, ' ').replace(/\s+/g, ' ').trim();
}

/**
 * Converts selected canonical country names (e.g. ['Japan', 'United Kingdom'])
 * into SQL ILIKE suffix patterns (e.g. ['%Japan', '%United Kingdom', '%England', ...]).
 */
export function getCountryLocationPatterns(countries: string[]): string[] {
    const patterns = new Set<string>();

    for (const rawCountry of countries) {
        const cleaned = sanitizePostgrestPattern(rawCountry);
        if (!cleaned) continue;

        const def = COUNTRY_BY_NAME.get(cleaned.toLowerCase());
        if (def) {
            for (const alias of def.aliases) {
                patterns.add(`%${alias}`);
            }
        } else {
            patterns.add(`%${cleaned}`);
        }
    }

    return Array.from(patterns);
}

/**
 * Builds a PostgREST .or() filter expression for brewery_location matching the selected countries.
 */
export function buildCountryOrFilter(countries: string[]): string | null {
    const patterns = getCountryLocationPatterns(countries);
    if (patterns.length === 0) return null;
    return patterns.map((pattern) => `brewery_location.ilike.${pattern}`).join(',');
}
