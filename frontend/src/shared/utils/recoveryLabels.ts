const REASON_COPY: Record<string, { label: string; explanation: string }> = {
  NO_AVAILABLE_STOCK: {
    label: "Out of stock",
    explanation: "Alternate supplier has no available inventory for this component.",
  },
  NO_SUPPLIER_CAPACITY: {
    label: "No capacity",
    explanation: "Alternate supplier capacity is currently zero.",
  },
  ARRIVAL_AFTER_STOCKOUT: {
    label: "Arrives after stockout",
    explanation: "Replenishment would arrive after inventory runs out.",
  },
  DEADLINE_CONSTRAINT: {
    label: "Misses order deadlines",
    explanation: "Delivery arrives too late to meet any affected customer order deadlines.",
  },
  INSUFFICIENT_CAPACITY: {
    label: "Insufficient capacity",
    explanation: "Available capacity cannot fulfill even the smallest eligible customer order.",
  },
  INCOMPLETE_EXPRESS_DATA: {
    label: "Express data missing",
    explanation: "Express shipping lead time or cost is not configured for this supplier.",
  },
  CAPACITY_LIMITED: {
    label: "Partial fulfillment",
    explanation: "Supplier capacity covers high-priority orders, leaving lower-priority orders at risk.",
  },
};

const LEVER_COPY: Record<string, string> = {
  ALTERNATE_SOURCING: "Alternate Supplier",
  EXPRESS_FREIGHT: "Express Shipping",
  ORDER_PRIORITIZATION: "Order Prioritization",
};

export function describeReasonCode(code: string): {
  code: string;
  label: string;
  explanation: string;
} {
  const normalized = code.trim().toUpperCase();
  const match = REASON_COPY[normalized];
  if (match) {
    return { code: normalized, ...match };
  }
  const readable = normalized
    .toLowerCase()
    .replace(/_/g, " ")
    .replace(/^\w/, (c) => c.toUpperCase());
  return {
    code: normalized,
    label: readable,
    explanation: readable,
  };
}

export function formatRecoveryLever(lever: string): string {
  const normalized = lever.trim().toUpperCase();
  return (
    LEVER_COPY[normalized] ??
    normalized
      .toLowerCase()
      .replace(/_/g, " ")
      .replace(/\b\w/g, (c) => c.toUpperCase())
  );
}
