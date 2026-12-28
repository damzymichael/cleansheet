import { useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { useQuery, keepPreviousData } from "@tanstack/react-query";
import { isAxiosError } from "axios";
import { ArrowLeft, Phone, MapPin, Calendar, CreditCard, Wallet } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import Layout from "@/components/layout";
import { Pagination } from "@/components/pagination";
import { api } from "@/lib/axios";
import type { ApiResponse, PaginatedData, ServerCustomer, ServerEntry } from "@/lib/types";

const PAGE_SIZE = 10;

const formatDate = (date: string) =>
    new Date(date).toLocaleDateString("en-NG", { day: "numeric", month: "short", year: "numeric" });

export default function CustomerDetail() {
    const { id } = useParams();
    // Remount per customer so pagination never carries over between profiles
    return <CustomerProfile key={id} id={id!} />;
}

function CustomerProfile({ id }: { id: string }) {
    const navigate = useNavigate();
    const [page, setPage] = useState(1);

    const customerQuery = useQuery({
        queryKey: ["customers", "detail", id],
        queryFn: async () => {
            const { data } = await api.get<ApiResponse<ServerCustomer>>(`/customers/${id}`);
            return data.data;
        },
    });

    const entriesQuery = useQuery({
        queryKey: ["entries", "customer", id, page],
        queryFn: async () => {
            const { data } = await api.get<ApiResponse<PaginatedData<ServerEntry>>>("/entries", {
                params: { customer_id: id, page, limit: PAGE_SIZE },
            });
            return data.data;
        },
        placeholderData: keepPreviousData,
    });

    const customer = customerQuery.data;
    const customerEntries = entriesQuery.data?.items ?? [];
    const meta = entriesQuery.data?.meta;

    if (customerQuery.isPending) {
        return (
            <Layout>
                <div className="text-center py-20 text-muted-foreground">
                    <p className="text-lg">Loading customer...</p>
                </div>
            </Layout>
        );
    }

    if (!customer) {
        // 422 means the id in the URL is not a valid customer id
        const status = isAxiosError(customerQuery.error) ? customerQuery.error.response?.status : undefined;
        const notFound = status === 404 || status === 422;
        return (
            <Layout>
                <div className="flex flex-col items-center justify-center py-20">
                    <p className="text-muted-foreground mb-4">
                        {notFound ? "Customer not found" : "Could not load this customer"}
                    </p>
                    <div className="flex gap-2">
                        {!notFound && (
                            <Button variant="outline" onClick={() => customerQuery.refetch()}>
                                Try again
                            </Button>
                        )}
                        <Button onClick={() => navigate("/customers")}>Back to Customers</Button>
                    </div>
                </div>
            </Layout>
        );
    }

    return (
        <Layout>
            <div className="space-y-8 max-w-5xl mx-auto pb-10">
                {/* Header/Breadcrumbs */}
                <div className="flex items-center gap-4">
                    <Button variant="ghost" size="icon" onClick={() => navigate("/customers")} className="rounded-full">
                        <ArrowLeft className="w-5 h-5" />
                    </Button>
                    <div>
                        <h1 className="text-3xl font-bold text-foreground">{customer.name}</h1>
                        <p className="text-muted-foreground">Customer Profile & History</p>
                    </div>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
                    {/* Sidebar: Info */}
                    <div className="space-y-6">
                        <Card className="border-border shadow-sm overflow-hidden">
                            <div className="h-24 bg-primary/10 flex items-center justify-center">
                                <div className="h-16 w-16 rounded-full bg-primary flex items-center justify-center text-primary-foreground text-2xl font-bold">
                                    {customer.name.charAt(0)}
                                </div>
                            </div>
                            <CardContent className="pt-6 space-y-5">
                                <div className="space-y-4">
                                    <div className="flex items-start gap-3">
                                        <Phone className="w-4 h-4 text-muted-foreground mt-1" />
                                        <div>
                                            <p className="text-xs font-bold text-muted-foreground uppercase tracking-wider">
                                                Phone
                                            </p>
                                            <p className="text-foreground">{customer.phone_number || "No phone provided"}</p>
                                        </div>
                                    </div>
                                    <div className="flex items-start gap-3">
                                        <MapPin className="w-4 h-4 text-muted-foreground mt-1" />
                                        <div>
                                            <p className="text-xs font-bold text-muted-foreground uppercase tracking-wider">
                                                Address
                                            </p>
                                            <p className="text-foreground">
                                                {customer.address || "No address provided"}
                                            </p>
                                        </div>
                                    </div>
                                </div>
                            </CardContent>
                        </Card>

                        {/* Summary Stats */}
                        <div className="grid grid-cols-1 gap-4">
                            <Card className="bg-muted/30 border-none">
                                <CardContent className="pt-6">
                                    <div className="flex items-center justify-between mb-2">
                                        <p className="text-sm font-medium text-muted-foreground">Total Value</p>
                                        <CreditCard className="w-4 h-4 text-primary" />
                                    </div>
                                    <p className="text-2xl font-bold text-foreground">
                                        ₦{customer.total_value.toLocaleString()}
                                    </p>
                                </CardContent>
                            </Card>
                            <Card className="bg-muted/30 border-none">
                                <CardContent className="pt-6">
                                    <div className="flex items-center justify-between mb-2">
                                        <p className="text-sm font-medium text-muted-foreground">Unpaid</p>
                                        <Wallet className="w-4 h-4 text-primary" />
                                    </div>
                                    <p className="text-2xl font-bold text-foreground">
                                        ₦{customer.unpaid_value.toLocaleString()}
                                    </p>
                                    <p className="text-xs text-muted-foreground mt-1">
                                        {customer.unpaid_entries} unpaid{" "}
                                        {customer.unpaid_entries === 1 ? "entry" : "entries"}
                                    </p>
                                </CardContent>
                            </Card>
                            <Card className="bg-muted/30 border-none">
                                <CardContent className="pt-6">
                                    <div className="flex items-center justify-between mb-2">
                                        <p className="text-sm font-medium text-muted-foreground">Entries</p>
                                        <Calendar className="w-4 h-4 text-primary" />
                                    </div>
                                    <p className="text-2xl font-bold text-foreground">{customer.number_of_entries.toLocaleString()}</p>
                                </CardContent>
                            </Card>
                        </div>
                    </div>

                    {/* Main Content: History */}
                    <div className="md:col-span-2 space-y-6">
                        <div className="flex items-center justify-between mb-2">
                            <h2 className="text-xl font-bold text-foreground">Entry History</h2>
                            <Badge variant="outline" className="font-normal">
                                {customer.number_of_entries} Total Records
                            </Badge>
                        </div>

                        {entriesQuery.isPending ? (
                            <p className="text-center py-20 text-muted-foreground">Loading entries...</p>
                        ) : entriesQuery.isError ? (
                            <div className="flex flex-col items-center gap-4 py-20">
                                <p className="text-muted-foreground">Could not load entries</p>
                                <Button variant="outline" onClick={() => entriesQuery.refetch()}>
                                    Try again
                                </Button>
                            </div>
                        ) : customerEntries.length === 0 ? (
                            <Card className="border-dashed border-2 bg-transparent">
                                <CardContent className="py-20 text-center">
                                    <p className="text-muted-foreground">No laundry entries found for this customer.</p>
                                </CardContent>
                            </Card>
                        ) : (
                            <div className="space-y-4">
                                {customerEntries.map(entry => (
                                    <Card
                                        key={entry.id}
                                        className="border-border shadow-none"
                                    >
                                        <CardContent className="p-5 flex items-center justify-between">
                                            <div className="space-y-2">
                                                <div className="flex items-center gap-3">
                                                    <p className="font-semibold text-lg">
                                                        ₦{entry.price.toLocaleString()}
                                                    </p>
                                                    <Badge variant={entry.paid ? "default" : "secondary"}>
                                                        {entry.paid ? "Paid" : "Unpaid"}
                                                    </Badge>
                                                </div>
                                                <p className="text-sm text-muted-foreground">
                                                    {entry.items
                                                        .map(i => `${i.quantity}x ${i.cloth_name}`)
                                                        .join(", ")}
                                                </p>
                                                <div className="flex items-center gap-2 text-xs text-muted-foreground font-medium">
                                                    {entry.created_at && (
                                                        <span>Created: {formatDate(entry.created_at)}</span>
                                                    )}
                                                    {entry.due_date && <span>Due: {formatDate(entry.due_date)}</span>}
                                                </div>
                                            </div>
                                        </CardContent>
                                    </Card>
                                ))}
                            </div>
                        )}

                        {meta && (
                            <Pagination
                                currentPage={page}
                                totalPages={meta.total_pages}
                                totalItems={meta.total_items}
                                pageSize={PAGE_SIZE}
                                onPageChange={setPage}
                                isLoading={entriesQuery.isFetching}
                            />
                        )}
                    </div>
                </div>
            </div>
        </Layout>
    );
}
