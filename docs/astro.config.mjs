// SPDX-FileCopyrightText: © 2026 Tyler Nivin
// SPDX-License-Identifier: MIT

// @ts-check
import { defineConfig } from "astro/config";
import starlight from "@astrojs/starlight";

// https://astro.build/config
export default defineConfig({
  site: "https://nivintw.github.io",
  base: "/copier-everything",
  integrations: [
    starlight({
      title: "copier-everything",
      description:
        "Copier project template: clone the spine, snap on the parts. Decoupled Python, Ansible, and infra modules over a language-agnostic quality baseline.",
      favicon: "/favicon.svg",
      logo: {
        src: "./src/assets/logo.svg",
        alt: "copier-everything",
      },
      social: [
        {
          icon: "github",
          label: "GitHub",
          href: "https://github.com/nivintw/copier-everything",
        },
      ],
      editLink: {
        baseUrl: "https://github.com/nivintw/copier-everything/edit/main/docs/",
      },
      lastUpdated: true,
      customCss: ["./src/styles/custom.css"],
      sidebar: [
        { label: "Overview", link: "/" },
        { label: "Usage & Adoption", slug: "usage" },
        { label: "Quality Baseline", slug: "baseline" },
        { label: "Modules & Levers", slug: "modules" },
        { label: "Template Questions", slug: "questions" },
        { label: "Design Model", slug: "design" },
      ],
    }),
  ],
});
