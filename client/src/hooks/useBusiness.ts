import { useQuery, type QueryClient } from "@tanstack/react-query";
import { api } from "@/lib/axios";

export type Business = {
    name?: string;
    phone_number?: string;
    address?: string;
    bank_name?: string;
    account_number?: string;
    account_name?: string;
    default_delivery_price?: number;
};

type BusinessResponse = {
    success: boolean;
    message: string;
    data: Business;
};

export const businessQueryKey = ["business"] as const;

async function fetchBusiness(): Promise<Business> {
    const res = await api.get<BusinessResponse>("/business");
    return res.data.data;
}

export const businessQueryOptions = {
    queryKey: businessQueryKey,
    queryFn: fetchBusiness,
};

/** Shared hook: every caller gets the same cached shape (the unwrapped `data` object). */
export function useBusiness() {
    return useQuery(businessQueryOptions);
}

/** Imperative fetch that reuses the shared cache (e.g. inside event handlers). */
export function fetchBusinessCached(queryClient: QueryClient, staleTime = 60_000) {
    return queryClient.fetchQuery({ ...businessQueryOptions, staleTime });
}
