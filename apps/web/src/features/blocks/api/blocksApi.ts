import type { components } from "@spoons-up/api-client";

import { apiClient } from "../../../lib/api";

export type Block = components["schemas"]["BlockResponse"];
export type BlockFields = components["schemas"]["CreateBlockRequest"];

export function createBlock(fields: BlockFields) {
  return apiClient.POST("/api/v1/blocks", { body: fields });
}

export function updateBlock(blockId: string, fields: BlockFields) {
  return apiClient.PATCH("/api/v1/blocks/{block_id}", {
    params: { path: { block_id: blockId } },
    body: fields,
  });
}

export function deleteBlock(blockId: string) {
  return apiClient.DELETE("/api/v1/blocks/{block_id}", {
    params: { path: { block_id: blockId } },
  });
}
