CREATE TABLE IF NOT EXISTS recipes (
  id int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name text UNIQUE NOT NULL,
  body text NOT NULL,
  search tsvector GENERATED ALWAYS AS (to_tsvector('english', body)) stored
);

CREATE INDEX IF NOT EXISTS ON recipes USING gin (search);

ALTER TABLE recipes add column embedding vector(768);

CREATE INDEX ON recipes USING hnsw (embedding vector_cosine_ops);


-- to update vectors 
-- find any recipes with updated timestamp newer
-- than the last embedding timestamp

-- clear embeddings whenever we change data

-- or trigger the update immediately



-- insert into recipes (name, body) values
--   ('banana-oat-pancakes.md', '# Banana Oat Pancakes
-- Ready in 15 minutes. A breakfast with no added sugar.

-- ## Ingredients
-- - 2 ripe bananas
-- - 1 cup oats
-- - 2 eggs
-- - 1 tsp cinnamon
-- - maple syrup

-- ## Steps
-- 1. Blend bananas, oats, eggs and cinnamon.
-- 2. Cook small pancakes on a buttered pan.
-- 3. Serve with maple syrup.'),
--   ('black-bean-chili.md', '# Black Bean Chili
-- Ready in 45 minutes. No meat at all, hearty and smoky.

-- ## Ingredients
-- - 2 cans black beans
-- - 1 can crushed tomatoes
-- - 1 onion
-- - 2 tbsp chili powder
-- - 1 tsp smoked paprika
-- - sour cream

-- ## Steps
-- 1. Soften the onion.
-- 2. Add beans, tomatoes and spices, simmer 30 minutes.
-- 3. Top with sour cream.'),
--   ('chocolate-mug-cake.md', '# Chocolate Mug Cake
-- Ready in 3 minutes. A single-serving dessert in the microwave.

-- ## Ingredients
-- - 4 tbsp flour
-- - 2 tbsp cocoa powder
-- - 3 tbsp sugar
-- - 3 tbsp milk
-- - 1 tbsp oil
-- - chocolate chips

-- ## Steps
-- 1. Mix everything in a mug.
-- 2. Microwave for 70 seconds.'),
--   ('creamy-tomato-pasta.md', '# Creamy Tomato Pasta
-- Ready in 25 minutes. Comfort food from pantry staples.

-- ## Ingredients
-- - 1 lb penne
-- - 1 can crushed tomatoes
-- - 1/2 cup heavy cream
-- - parmesan
-- - garlic

-- ## Steps
-- 1. Boil the penne.
-- 2. Simmer tomatoes and garlic, stir in cream.
-- 3. Toss with pasta and parmesan.'),
--   ('garlic-butter-chicken.md', '# Garlic Butter Chicken
-- Ready in 25 minutes. A fast weeknight dinner.

-- ## Ingredients
-- - 4 chicken thighs
-- - 3 tbsp butter
-- - 5 cloves garlic
-- - 1 lemon
-- - fresh parsley

-- ## Steps
-- 1. Season the chicken with salt and pepper.
-- 2. Sear skin-side down for 8 minutes, flip, cook 6 more.
-- 3. Add butter and garlic, baste, finish with lemon and parsley.'),
--   ('lemon-herb-salmon.md', '# Lemon Herb Salmon
-- Ready in 20 minutes. Light fish dinner, sheet pan.

-- ## Ingredients
-- - 2 salmon fillets
-- - 1 lemon
-- - fresh dill
-- - asparagus
-- - olive oil

-- ## Steps
-- 1. Lay salmon and asparagus on a sheet pan with olive oil.
-- 2. Top with lemon slices and dill.
-- 3. Bake at 400F for 12 minutes.'),
--   ('thai-green-curry.md', '# Thai Green Curry
-- Ready in 35 minutes. Hot and spicy, with chicken and coconut milk.

-- ## Ingredients
-- - 1 lb chicken breast
-- - 1 can coconut milk
-- - 3 tbsp green curry paste
-- - 1 red bell pepper
-- - fresh basil
-- - jasmine rice

-- ## Steps
-- 1. Fry the curry paste for a minute.
-- 2. Add coconut milk and sliced chicken, simmer 15 minutes.
-- 3. Add pepper and basil, serve over rice.'),
--   ('turkey-tacos.md', '# Turkey Tacos
-- Ready in 20 minutes. Taco night for the whole family.

-- ## Ingredients
-- - 1 lb ground turkey
-- - 1 packet taco seasoning
-- - 8 small tortillas
-- - shredded lettuce
-- - shredded cheddar
-- - salsa

-- ## Steps
-- 1. Brown the turkey in a skillet.
-- 2. Stir in the taco seasoning and a splash of water, simmer 5 minutes.
-- 3. Fill the tortillas and top with lettuce, cheese and salsa.'),
--   ('shrimp-fried-rice.md', '# Shrimp Fried Rice
-- Ready in 20 minutes. Uses up leftover rice.

-- ## Ingredients
-- - 2 cups cooked rice
-- - 1/2 lb shrimp
-- - 2 eggs
-- - frozen peas and carrots
-- - soy sauce
-- - green onions

-- ## Steps
-- 1. Scramble the eggs and set aside.
-- 2. Stir-fry the shrimp until pink.
-- 3. Add rice, peas and carrots, soy sauce and eggs. Top with green onions.'),
--   ('mushroom-risotto.md', '# Mushroom Risotto
-- Ready in 40 minutes. Creamy and cozy, no meat.

-- ## Ingredients
-- - 1 1/2 cups arborio rice
-- - 8 oz mushrooms
-- - 1 onion
-- - 4 cups vegetable broth
-- - parmesan
-- - butter

-- ## Steps
-- 1. Brown the mushrooms in butter, then soften the onion.
-- 2. Toast the rice, then add broth one ladle at a time, stirring.
-- 3. Finish with parmesan and a knob of butter.');
