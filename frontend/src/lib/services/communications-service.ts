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
};
