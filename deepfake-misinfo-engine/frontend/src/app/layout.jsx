import "./globals.css";

export const metadata = {
  title: "Deepfake Video & Misinformation Detection Engine",
  description:
    "Multimodal forensic detection powered by XceptionNet (FaceForensics++) and RoBERTa (LIAR).",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body className="bg-slate-950 text-slate-100 antialiased">{children}</body>
    </html>
  );
}
