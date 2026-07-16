import { useQuery } from "@tanstack/react-query";

import { api } from "./client";

export const metadataKeys = {
  all: ["metadata"] as const,
  fields: ["metadata", "fields"] as const,
  groups: ["metadata", "groups"] as const,
  types: ["metadata", "types"] as const,
  descriptionStatus: ["metadata", "description-status"] as const,
};

export function useFields(includeInactive = true) {
  return useQuery({ queryKey: [...metadataKeys.fields, includeInactive], queryFn: () => api.fields(includeInactive) });
}

export function useFieldGroups() {
  return useQuery({ queryKey: metadataKeys.groups, queryFn: api.fieldGroups });
}

export function useFieldTypes() {
  return useQuery({ queryKey: metadataKeys.types, queryFn: api.fieldTypes });
}

export function useDescriptionStatus() {
  return useQuery({ queryKey: metadataKeys.descriptionStatus, queryFn: api.descriptionStatus });
}
