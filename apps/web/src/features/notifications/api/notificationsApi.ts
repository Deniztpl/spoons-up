import type { components } from "@spoons-up/api-client";

import { apiClient } from "../../../lib/api";

export type Notifications = components["schemas"]["NotificationsResponse"];
export type NotificationChanges = components["schemas"]["UpdateNotificationsRequest"];

export function getNotifications() {
  return apiClient.GET("/api/v1/notifications");
}

export function updateNotifications(changes: NotificationChanges) {
  return apiClient.PATCH("/api/v1/notifications", { body: changes });
}

export function sendTestNotification() {
  return apiClient.POST("/api/v1/notifications/test");
}
