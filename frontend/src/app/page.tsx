import StudioApp from "@/components/StudioApp";
import { LanguageProvider } from "@/lib/i18n";

export default function HomePage() {
  return (
    <LanguageProvider>
      <StudioApp />
    </LanguageProvider>
  );
}
