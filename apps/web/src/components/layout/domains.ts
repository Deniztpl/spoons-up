export type Domain = "goals-and-habits" | "nutrition";

// Where choosing a domain in the header leads.
export const domainHome: Record<Domain, string> = {
  "goals-and-habits": "/today",
  nutrition: "/nutrition",
};

// Every page belongs to one domain; the address decides which one the layout shows.
export function domainOf(pathname: string): Domain {
  return pathname.startsWith("/nutrition") ? "nutrition" : "goals-and-habits";
}
