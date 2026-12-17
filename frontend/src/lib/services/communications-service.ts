import apiClient from "../api-client";

export interface ContactEnquiryPayload {
  name: string;
  email: string;
  subject: string;
  message: string;
}

export interface ContactEnquiryResponse {
  id: number;
  status: "new" | "in_progress" | "resolved" | "archived";
  created_at: string;
  acknowledgement_email_sent: boolean;
  message: string;
}

export interface NewsletterSubscribePayload {
  email: string;
}

export interface NewsletterSubscribeResponse {
  status: "pending_confirmation";
  message: string;
}

export interface NewsletterTokenPayload {
  token: string;
}

export interface NewsletterConfirmResponse {
  status: "confirmed";
  message: string;
}

export interface NewsletterUnsubscribeResponse {
  status: "unsubscribed";
  message: string;
}

export const communicationsService = {
  submitContactEnquiry: async (
    payload: ContactEnquiryPayload,
  ): Promise<ContactEnquiryResponse> => {
    const response = await apiClient.post<ContactEnquiryResponse>(
      "/communications/contact/",
      payload,
    );
    return response.data;
  },

  subscribeNewsletter: async (
    payload: NewsletterSubscribePayload,
  ): Promise<NewsletterSubscribeResponse> => {
    const response = await apiClient.post<NewsletterSubscribeResponse>(
      "/communications/newsletter/subscribe/",
      payload,
    );
    return response.data;
  },

  confirmNewsletterSubscription: async (
    payload: NewsletterTokenPayload,
  ): Promise<NewsletterConfirmResponse> => {
    const response = await apiClient.post<NewsletterConfirmResponse>(
      "/communications/newsletter/confirm/",
      payload,
    );
    return response.data;
  },

  unsubscribeNewsletter: async (
    payload: NewsletterTokenPayload,
  ): Promise<NewsletterUnsubscribeResponse> => {
    const response = await apiClient.post<NewsletterUnsubscribeResponse>(
      "/communications/newsletter/unsubscribe/",
      payload,
    );
    return response.data;
  },
};
