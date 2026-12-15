import { test, expect } from "@playwright/test";

const samplePlace = {
  id: "MM046",
  destination_id: "MM046",
  destination_name: "Inle Lake",
  name: "Inle Lake",
  state_region: "Shan State",
  town_or_area: "Nyaungshwe",
  category: "Nature",
  description: "A freshwater lake with floating gardens and stilt villages.",
  user_rating: 4.7,
  recommended_duration: "1-2 days",
};

async function mockApi(page) {
  const calls = [];
  await page.route("**/api/**", async (route) => {
    const req = route.request();
    const url = new URL(req.url());
    const path = url.pathname;
    if (path === "/api/health") {
      return route.fulfill({ status: 200, json: { status: "ok" } });
    }
    if (path === "/api/auth/me") {
      return route.fulfill({
        status: 200,
        json: { user: { id: 7, username: "tester", role: "user" } },
      });
    }
    if (path === "/api/destinations/engagement") {
      return route.fulfill({
        status: 200,
        json: {
          destinations: {
            MM046: { like_count: 7, liked_by_me: false },
          },
        },
      });
    }
    if (path === "/api/personalization/recommendations") {
      return route.fulfill({
        status: 200,
        json: { results: [samplePlace], personalization: {} },
      });
    }
    if (path === "/api/personalization/summary") {
      return route.fulfill({ status: 200, json: { destinations: {} } });
    }
    if (path === "/api/personalization/event") {
      const body = req.postDataJSON();
      return route.fulfill({
        status: 200,
        json: {
          success: true,
          active: body.event_type === "like",
          like_count: body.event_type === "like" ? 8 : 7,
        },
      });
    }
    if (path === "/api/destinations") {
      return route.fulfill({ status: 200, json: { results: [samplePlace] } });
    }
    if (path === "/api/itinerary/origins") {
      return route.fulfill({
        status: 200,
        json: {
          results: [
            { value: "Yangon", label: "Yangon", area: "Yangon" },
            { value: "Mandalay", label: "Mandalay", area: "Mandalay" },
          ],
        },
      });
    }
    if (path === "/api/itinerary/route-suggestions") {
      return route.fulfill({ status: 200, json: { results: [] } });
    }
    if (path === "/api/recommendations") {
      calls.push({ path, body: req.postDataJSON() });
      return route.fulfill({ status: 200, json: { results: [samplePlace] } });
    }
    if (path === "/api/itinerary") {
      calls.push({ path, body: req.postDataJSON() });
      return route.fulfill({
        status: 200,
        json: {
          feasible: true,
          origin: "Yangon",
          return_destination: "Yangon",
          actual_days: 1,
          travelers: 1,
          estimated_total_mmk: 125000,
          days: {
            "Day 1": [{
              ...samplePlace,
              estimated_visit_duration_hours: 2,
              estimated_leg_road_distance_km: 12,
              estimated_leg_route_source: "coordinate estimate",
            }],
          },
          daily_breakdown: {
            "Day 1": {
              total_time_hours: 6,
              route_distance_km: 12,
              total_mmk: 125000,
              overnight_stop: "Nyaungshwe",
            },
          },
          cost_breakdown: {
            transport_mmk: 25000,
            accommodation_mmk: 45000,
            food_mmk: 25000,
            entrance_mmk: 10000,
            local_transport_mmk: 10000,
            other_mmk: 10000,
          },
          routing: { road_network_used: false },
          distance_basis_note: "Coordinate-based distance estimates are used.",
          cost_basis_note: "Costs are illustrative demo estimates.",
        },
      });
    }
    return route.fulfill({ status: 200, json: { results: [] } });
  });
  return calls;
}

test("Burmese destination search submits the query and renders matching results", async ({ page }) => {
  const calls = await mockApi(page);
  await page.goto("/");
  const search = page.getByPlaceholder("ရှာဖွေရန်");
  await search.fill("အင်းလေးကန်");
  await page.getByRole("button", { name: "Search" }).click();

  await expect(page.getByRole("heading", { name: "Inle Lake" })).toBeVisible();
  expect(calls.some((call) => call.path === "/api/recommendations" && call.body.query === "အင်းလေးကန်")).toBeTruthy();
});

test("AI Itinerary Planner accepts trip inputs and renders a compact estimate summary", async ({ page }) => {
  const calls = await mockApi(page);
  await page.goto("/itinerary");

  await expect(page.getByText("AI Itinerary Planner")).toBeVisible();
  await page.getByLabel("Where would you like to go?").fill("ပုဂံ (Bagan)");
  await page.getByLabel("Starting city / township").fill("Yangon");
  await page.getByLabel("Return destination").fill("Yangon");
  await page.getByRole("button", { name: "Generate my itinerary" }).click();

  await expect(page.locator(".itinerary-summary h2")).toHaveText("125,000 MMK");
  await expect(page.getByText("Estimated cost breakdown")).toBeVisible();
  await expect(page.getByText("ခန့်မှန်းကုန်ကျစရိတ်")).toBeVisible();
  await expect(page.getByText("ခရီးအကွာအဝေး၊ အချိန်နှင့် ကုန်ကျစရိတ်များသည် ခန့်မှန်းချက်များဖြစ်သည်။")).toBeVisible();
  await expect(page.getByText("How travel estimates are calculated")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Inle Lake" })).toBeVisible();
  expect(calls.some((call) => call.path === "/api/itinerary" && call.body.query === "ပုဂံ (Bagan)")).toBeTruthy();
});

test("signed-in user can Like a destination and sees the shared count update", async ({ page }) => {
  await mockApi(page);
  await page.addInitScript(() => {
    localStorage.setItem("sd_auth_token", "e2e-test-token");
  });
  await page.goto("/");

  await expect(page.getByText("Hi, tester")).toBeVisible();
  await page.getByPlaceholder("ရှာဖွေရန်").fill("အင်းလေးကန်");
  await page.getByRole("button", { name: "Search" }).click();

  const likeButton = page.getByRole("button", { name: "Like Inle Lake" });
  await expect(likeButton).toBeVisible();
  await expect(likeButton.locator(".heart-count")).toHaveText("7");
  await likeButton.click();

  await expect(likeButton).toHaveAttribute("aria-pressed", "true");
  await expect(likeButton.locator(".heart-count")).toHaveText("8");
});


test("mobile viewport keeps itinerary and mobile app navigation reachable", async ({ page }) => {
  await mockApi(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  const itineraryLink = page.locator('.site-header nav a[href="/itinerary"]');
  const mobileAppLink = page.locator('.site-header nav a[href="/mobile-app"]');
  await expect(itineraryLink).toBeVisible();
  await expect(mobileAppLink).toBeVisible();
  await mobileAppLink.click();
  await expect(page.getByRole("heading", { name: "Your Myanmar travel companion, in your pocket." })).toBeVisible();
  await expect(page.getByText("Under Development")).toBeVisible();
});
