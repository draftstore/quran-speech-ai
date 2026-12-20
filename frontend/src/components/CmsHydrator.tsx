"use client";

import { useEffect } from "react";
import { applySiteFont, CmsSection, fetchCmsFromDb, saveCmsSections } from "@/lib/cms";

interface SiteCmsPayload {
  fontId?: string;
  sections?: CmsSection[];
}

export function CmsHydrator() {
  useEffect(() => {
    fetchCmsFromDb<SiteCmsPayload>("site_sections").then((data) => {
      if (!data) return;
      if (typeof data.fontId === "string") {
        applySiteFont(data.fontId);
      }
      if (Array.isArray(data.sections) && data.sections.length > 0) {
        saveCmsSections(data.sections);
      }
    });
  }, []);

  return null;
}