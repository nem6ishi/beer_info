import { supabase } from './supabase'
import { buildCountryOrFilter, getCountryLocationPatterns } from './countries'

export interface GetGroupedBeersOptions {
    search: string;
    sort: string;
    page: number;
    limit: number;
    shop: string;
    min_abv: string | null;
    max_abv: string | null;
    min_ibu: string | null;
    max_ibu: string | null;
    min_rating: string | null;
    style_filter: string | null;
    stock_filter: string | null;
    product_type: string | null;
    brewery_filter: string | null;
    country_filter?: string | null;
    untappd_status?: string | null;
    days?: string | null;
    only_sale?: string | null;
}

const GROUPED_BEERS_SELECT = 'untappd_url, beer_name, brewery_name, style, abv, ibu, rating, rating_count, beer_image, brewery_logo, brewery_location, brewery_type, untappd_updated_at, is_set, product_type, is_sale, sale_tag, expiry_notice, min_price, max_price, newest_seen, items';

const quotePostgrestValue = (value: string): string =>
    `"${value.replace(/\\/g, '\\\\').replace(/"/g, '\\"')}"`;

export async function getGroupedBeers(options: GetGroupedBeersOptions) {
    const {
        search, sort, page, limit, shop,
        min_abv, max_abv, min_ibu, max_ibu, min_rating,
        style_filter, stock_filter, product_type, brewery_filter, country_filter, untappd_status, days, only_sale
    } = options;

    const offset = (page - 1) * limit;
    const effectiveStockFilter = stock_filter || 'in_stock';

    const buildQuery = () => {
        let q = supabase
            .from('beer_groups_view')
            .select(GROUPED_BEERS_SELECT, { count: 'exact' });

        if (days) {
            const daysNum = parseInt(days, 10);
            if (!isNaN(daysNum) && daysNum > 0) {
                const thresholdDate = new Date();
                thresholdDate.setDate(thresholdDate.getDate() - daysNum);
                q = q.gte('newest_seen', thresholdDate.toISOString());
            }
        }

        if (only_sale === '1') {
            q = q.eq('is_sale', true);
        }

        if (search) {
            const safeSearch = search.replace(/[,()]/g, ' ').replace(/\s+/g, ' ').trim();
            if (safeSearch) {
                q = q.or(`beer_name.ilike.%${safeSearch}%,brewery_name.ilike.%${safeSearch}%`);
            }
        }

        if (min_abv) q = q.gte('abv', min_abv);
        if (max_abv) q = q.lte('abv', max_abv);
        if (min_ibu) q = q.gte('ibu', min_ibu);
        if (max_ibu) q = q.lte('ibu', max_ibu);
        if (min_rating) q = q.gte('rating', min_rating);

        if (style_filter) {
            const styles = style_filter.normalize('NFC').split('|').map(s => s.trim()).filter(Boolean);
            if (styles.length > 0) q = q.in('style', styles);
        }

        if (brewery_filter) {
            const breweries = brewery_filter.normalize('NFC').split('|').map(s => s.trim()).filter(Boolean);
            if (breweries.length > 0) q = q.in('brewery_name', breweries);
        }

        if (country_filter) {
            const countries = country_filter.normalize('NFC').split('|').map(s => s.trim()).filter(Boolean);
            const countryOrFilter = buildCountryOrFilter(countries);
            if (countryOrFilter) q = q.or(countryOrFilter);
        }

        if (shop) {
            const shops = shop.normalize('NFC').split('|').map(s => s.trim()).filter(Boolean);
            if (shops.length > 0) {
                if (shops.length === 1) {
                    const s = shops[0];
                    if (effectiveStockFilter === 'in_stock') {
                        q = q.contains('items', `[{"shop":"${s}","stock_status":"In Stock"}]`);
                    } else if (effectiveStockFilter === 'sold_out') {
                        q = q.contains('items', `[{"shop":"${s}","stock_status":"Sold Out"}]`);
                        q = q.not('items', 'cs', `[{"shop":"${s}","stock_status":"In Stock"}]`);
                    } else {
                        q = q.contains('items', `[{"shop":"${s}"}]`);
                    }
                } else {
                    if (effectiveStockFilter === 'in_stock') {
                        const orFilters = shops
                            .map(s => `items.cs.${quotePostgrestValue(JSON.stringify([{ shop: s, stock_status: 'In Stock' }]))}`)
                            .join(',');
                        q = q.or(orFilters);
                    } else if (effectiveStockFilter === 'sold_out') {
                        const orFilters = shops
                            .map(s => `items.cs.${quotePostgrestValue(JSON.stringify([{ shop: s, stock_status: 'Sold Out' }]))}`)
                            .join(',');
                        q = q.or(orFilters);
                        for (const s of shops) {
                            q = q.not('items', 'cs', JSON.stringify([{ shop: s, stock_status: 'In Stock' }]));
                        }
                    } else {
                        const orFilters = shops
                            .map(s => `items.cs.${quotePostgrestValue(JSON.stringify([{ shop: s }]))}`)
                            .join(',');
                        q = q.or(orFilters);
                    }
                }
            }
        } else {
            if (effectiveStockFilter === 'in_stock') {
                q = q.contains('items', '[{"stock_status":"In Stock"}]');
            } else if (effectiveStockFilter === 'sold_out') {
                q = q.contains('items', '[{"stock_status":"Sold Out"}]');
                q = q.not('items', 'cs', '[{"stock_status":"In Stock"}]');
            }
        }

        if (product_type) {
            q = q.eq('product_type', product_type);
        }

        switch (sort) {
            case 'newest':
                q = q.order('newest_seen', { ascending: false, nullsFirst: false });
                break;
            case 'price_asc':
                q = q.order('min_price', { ascending: true, nullsFirst: false });
                break;
            case 'price_desc':
                q = q.order('max_price', { ascending: false, nullsFirst: false });
                break;
            case 'abv_desc':
                q = q.order('abv', { ascending: false, nullsFirst: false });
                break;
            case 'rating_desc':
                q = q.order('rating', { ascending: false, nullsFirst: false });
                break;
            case 'name_asc':
                q = q.order('beer_name', { ascending: true });
                break;
            default:
                q = q.order('newest_seen', { ascending: false, nullsFirst: false });
        }

        return q;
    };

    const fetchShopCounts = async () => {
        const styles = style_filter ? style_filter.normalize('NFC').split('|').map(s => s.trim()).filter(Boolean) : null;
        const breweries = brewery_filter ? brewery_filter.normalize('NFC').split('|').map(s => s.trim()).filter(Boolean) : null;
        const countries = country_filter ? country_filter.normalize('NFC').split('|').map(s => s.trim()).filter(Boolean) : [];
        const countryPatterns = countries.length > 0 ? getCountryLocationPatterns(countries) : [];

        const baseRpcParams = {
            search_query: search || null,
            p_min_abv: min_abv ? parseFloat(min_abv) : null,
            p_max_abv: max_abv ? parseFloat(max_abv) : null,
            p_min_ibu: min_ibu ? parseFloat(min_ibu) : null,
            p_max_ibu: max_ibu ? parseFloat(max_ibu) : null,
            p_min_rating: min_rating ? parseFloat(min_rating) : null,
            p_stock_filter: effectiveStockFilter === 'all' ? null : effectiveStockFilter,
            p_style_filter: styles && styles.length > 0 ? styles : null,
            p_brewery_filter: breweries && breweries.length > 0 ? breweries : null,
            p_product_type: product_type || null,
            p_untappd_status: untappd_status || null
        };

        if (countryPatterns.length > 0) {
            const res = await supabase.rpc('get_filtered_shop_counts', {
                ...baseRpcParams,
                p_country_patterns: countryPatterns
            });
            if (!res.error) return res;
        }

        return supabase.rpc('get_filtered_shop_counts', baseRpcParams);
    };

    let groupsData: any[] = [];
    let totalCount = 0;
    let countRes: any = { data: [] };

    // beer_groups_view only contains beers with a valid untappd_url;
    // when filtering for missing Untappd links, return empty immediately without hitting the view.
    if (untappd_status === 'missing') {
        countRes = await fetchShopCounts();
        const shopCounts: Record<string, number> = {};
        if (countRes.data) {
            countRes.data.forEach((item: any) => {
                shopCounts[item.shop] = Number(item.shop_count);
            });
        }
        return {
            groupsData: [],
            shopCounts,
            totalCount: 0
        };
    }

    try {
        const [dataRes, fetchedCounts] = await Promise.all([
            buildQuery().range(offset, offset + limit - 1),
            fetchShopCounts()
        ]);
        
        countRes = fetchedCounts;

        if (dataRes.error) {
            if (dataRes.error.code === '42883') {
                console.warn("⚠️ Database view returns 'json' instead of 'jsonb'. Falling back to in-memory filtering for shop/stock...");
                
                const buildFallbackQuery = () => {
                    let q = supabase
                        .from('beer_groups_view')
                        .select(GROUPED_BEERS_SELECT);

                    if (days) {
                        const daysNum = parseInt(days, 10);
                        if (!isNaN(daysNum) && daysNum > 0) {
                            const thresholdDate = new Date();
                            thresholdDate.setDate(thresholdDate.getDate() - daysNum);
                            q = q.gte('newest_seen', thresholdDate.toISOString());
                        }
                    }

                    if (only_sale === '1') {
                        q = q.eq('is_sale', true);
                    }

                    if (search) {
                        const safeSearch = search.replace(/[,()]/g, ' ').replace(/\s+/g, ' ').trim();
                        if (safeSearch) {
                            q = q.or(`beer_name.ilike.%${safeSearch}%,brewery_name.ilike.%${safeSearch}%`);
                        }
                    }
                    if (min_abv) q = q.gte('abv', min_abv);
                    if (max_abv) q = q.lte('abv', max_abv);
                    if (min_ibu) q = q.gte('ibu', min_ibu);
                    if (max_ibu) q = q.lte('ibu', max_ibu);
                    if (min_rating) q = q.gte('rating', min_rating);
                    if (style_filter) {
                        const styles = style_filter.normalize('NFC').split('|').map(s => s.trim()).filter(Boolean);
                        if (styles.length > 0) q = q.in('style', styles);
                    }
                    if (brewery_filter) {
                        const breweries = brewery_filter.normalize('NFC').split('|').map(s => s.trim()).filter(Boolean);
                        if (breweries.length > 0) q = q.in('brewery_name', breweries);
                    }
                    if (country_filter) {
                        const countries = country_filter.normalize('NFC').split('|').map(s => s.trim()).filter(Boolean);
                        const countryOrFilter = buildCountryOrFilter(countries);
                        if (countryOrFilter) q = q.or(countryOrFilter);
                    }
                    if (product_type) {
                        q = q.eq('product_type', product_type);
                    }

                    switch (sort) {
                        case 'newest':
                            q = q.order('newest_seen', { ascending: false, nullsFirst: false });
                            break;
                        case 'price_asc':
                            q = q.order('min_price', { ascending: true, nullsFirst: false });
                            break;
                        case 'price_desc':
                            q = q.order('max_price', { ascending: false, nullsFirst: false });
                            break;
                        case 'abv_desc':
                            q = q.order('abv', { ascending: false, nullsFirst: false });
                            break;
                        case 'rating_desc':
                            q = q.order('rating', { ascending: false, nullsFirst: false });
                            break;
                        case 'name_asc':
                            q = q.order('beer_name', { ascending: true });
                            break;
                        default:
                            q = q.order('newest_seen', { ascending: false, nullsFirst: false });
                    }
                    return q;
                };

                const fallbackRes = await buildFallbackQuery().limit(2000);
                if (fallbackRes.error) throw fallbackRes.error;

                let allGroups = fallbackRes.data || [];

                if (shop) {
                    const shops = shop.normalize('NFC').split('|').map(s => s.trim()).filter(Boolean);
                    if (shops.length > 0) {
                        allGroups = allGroups.filter(g => {
                            const items = (g.items as any[]) || [];
                            if (effectiveStockFilter === 'in_stock') {
                                return items.some(item => shops.includes(item.shop) && item.stock_status === 'In Stock');
                            } else if (effectiveStockFilter === 'sold_out') {
                                return items.some(item => shops.includes(item.shop) && item.stock_status !== 'In Stock');
                            } else {
                                return items.some(item => shops.includes(item.shop));
                            }
                        });
                    }
                } else {
                    if (effectiveStockFilter === 'in_stock') {
                        allGroups = allGroups.filter(g => {
                            const items = (g.items as any[]) || [];
                            return items.some(item => item.stock_status === 'In Stock');
                        });
                    } else if (effectiveStockFilter === 'sold_out') {
                        allGroups = allGroups.filter(g => {
                            const items = (g.items as any[]) || [];
                            return !items.some(item => item.stock_status === 'In Stock');
                        });
                    }
                }

                totalCount = allGroups.length;
                groupsData = allGroups.slice(offset, offset + limit);
            } else {
                throw dataRes.error;
            }
        } else {
            groupsData = dataRes.data || [];
            totalCount = dataRes.count || 0;
        }
    } catch (dbError) {
        console.error("DB query execution failed:", dbError);
        throw dbError;
    }

    const shopCounts: Record<string, number> = {};
    if (countRes.data) {
        countRes.data.forEach((item: any) => {
            shopCounts[item.shop] = Number(item.shop_count);
        });
    }

    return {
        groupsData,
        shopCounts,
        totalCount
    };
}
