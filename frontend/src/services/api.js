const API_BASE_URL = "http://172.16.15.96:8000";

export const chatWithCampusQuery = async (question) => {
  const response = await fetch(`${API_BASE_URL}/api/v1/chat`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      question: question,
      top_k: 3,
    }),
  });

  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || "Unable to get an answer.");
  }

  return data;
};