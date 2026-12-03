-- Catalogue wording: use a plain hyphen instead of the long dash (—) in titles, subtitles and descriptions,
-- so the cart, receipts and emails match the website text. Wording only: prices, files and ids are untouched.
-- Safe to run more than once.

update public.catalog_items
set title       = replace(title, ' — ', ' - '),
    subtitle    = replace(subtitle, ' — ', ' - '),
    description = replace(description, ' — ', ' - ')
where title like '%—%' or subtitle like '%—%' or description like '%—%';
