import { expect, test } from './fixtures';

test.describe('Omank', () => {
    test('Opens the home page', async ({ page }) => {
        await page.goto('/');
        await expect(page.getByRole('button', { name: 'Create new project' })).toBeVisible();
    });
});
