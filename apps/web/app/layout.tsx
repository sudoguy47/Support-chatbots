import "./globals.css";
import Shell from "@/components/Shell";

export const metadata = { title: "Enterprise AI Support Platform", description: "Trustworthy AI customer support automation" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <Shell>{children}</Shell>
      </body>
    </html>
  );
}
