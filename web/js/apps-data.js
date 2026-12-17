/* Apps: ready-made workflows for common jobs. Each is a list of steps for the Workflows page; {{name}} in a prompt is
   asked for when you run it. "from" is the index of an earlier step whose picture this step starts from. Models are
   not named here: the Workflows page picks a good one you can change. "cover" is the card picture on Explore Apps. */
window.OH_APPS = [
  { id: "campaign-pack", cover: "/assets/rita/portofino.webp", category: "Campaign", name: "One-Click Campaign Pack",
    blurb: "Full launch trio from one brief: 16:9 hero billboard, 1:1 social feed square, and 9:16 animated vertical reel.",
    steps: [
      { type: "image", aspect: "16:9", prompt: "Editorial hero campaign billboard for {{brand}} featuring {{product}}. Art direction: {{mood}}. Palette: {{palette}}. Magazine-cover photography, crisp lighting, generous negative space for copy" },
      { type: "image", from: 0, aspect: "1:1", prompt: "Square 1:1 social feed adaptation of the same {{brand}} campaign featuring {{product}}, matching exact lighting, styling and {{palette}} palette, tight centered framing for Instagram feed" },
      { type: "video", from: 0, aspect: "9:16", prompt: "Vertical 9:16 luxury launch reel for {{brand}}: slow editorial camera push-in on {{product}}, subtle fabric and light shimmer, cinematic motion" }] },
  { id: "product-ad", cover: "/assets/rita/blue-bag-desert.webp", category: "Marketing", name: "Product photo to short ad",
    blurb: "A clean studio shot of your product, the product in a real setting, then a short video.",
    steps: [
      { type: "image", aspect: "1:1", prompt: "Professional studio product photo of {{product}} on a seamless light background, soft shadow, sharp focus, commercial photography" },
      { type: "image", from: 0, aspect: "1:1", prompt: "The same {{product}} in a real setting: {{setting}}. Natural light, lifestyle photography, the product stays unchanged" },
      { type: "video", from: 1, aspect: "9:16", prompt: "Slow camera move around the product, soft natural light, subtle motion in the background" }] },
  { id: "social-post", cover: "/assets/previews/ads-singing.webp", category: "Marketing", name: "Square post and vertical story",
    blurb: "One idea as a square picture for the feed and a short vertical video for stories.",
    steps: [
      { type: "image", aspect: "1:1", prompt: "{{idea}}, bold composition, eye-catching, social media post" },
      { type: "video", from: 0, aspect: "9:16", prompt: "{{motion}}" }] },
  { id: "food-steam", cover: "/assets/previews/app-food-steam.webp", category: "Marketing", name: "Food photo that comes alive",
    blurb: "An appetizing dish, then a video with steam, sauce or a bite.",
    steps: [
      { type: "image", aspect: "4:3", prompt: "Overhead food photograph of {{dish}}, on a rustic table, warm window light, shallow depth of field, appetizing" },
      { type: "video", from: 0, aspect: "4:3", prompt: "Steam rising from the dish, slow push-in, soft light flickering" }] },
  { id: "logo-reveal", cover: "/assets/previews/app-logo-reveal.webp", category: "Branding", name: "Logo reveal",
    blurb: "A logo picture, then a short animated reveal.",
    steps: [
      { type: "image", aspect: "16:9", prompt: "Minimal logo mark for {{brand}}, {{style}}, centered on a clean dark background, vector style, high contrast" },
      { type: "video", from: 0, aspect: "16:9", prompt: "Logo reveal: the mark forms out of light particles, a soft glow, then settles" }] },
  { id: "album-cover", cover: "/assets/previews/app-album-cover.webp", category: "Music", name: "Album cover that moves",
    blurb: "A square cover for your song, then a looping animated version.",
    steps: [
      { type: "image", aspect: "1:1", prompt: "Album cover art for a {{genre}} song called {{title}}, striking, no text" },
      { type: "video", from: 0, aspect: "1:1", prompt: "Subtle looping motion: drifting light, slow parallax, the colors breathe" }] },
  { id: "storyboard", cover: "/assets/previews/ads-cinematic.webp", category: "Film", name: "Three-shot storyboard",
    blurb: "A scene as an establishing shot, a medium shot and a close-up, to plan a video.",
    steps: [
      { type: "image", aspect: "16:9", prompt: "Establishing wide shot: {{scene}}, cinematic, film still" },
      { type: "image", from: 0, aspect: "16:9", prompt: "Medium shot of the same scene: {{scene}}, same place, same lighting, film still" },
      { type: "image", from: 0, aspect: "16:9", prompt: "Close-up detail from the same scene: {{scene}}, same lighting, shallow depth of field, film still" }] },
  { id: "character-sheet", cover: "/assets/rita/casting-elara.jpg", category: "Film", name: "Character sheet to moving shot",
    blurb: "Design a character, show them in a new scene, then bring it to life.",
    steps: [
      { type: "image", aspect: "3:4", prompt: "Character design of {{character}}, full body, neutral pose, plain background, detailed" },
      { type: "image", from: 0, aspect: "16:9", prompt: "The same character in a new scene: {{scene}}. Keep the character's look unchanged" },
      { type: "video", from: 1, aspect: "16:9", prompt: "The character moves naturally, the camera slowly pushes in" }] },
  { id: "real-estate", cover: "/assets/previews/app-real-estate.webp", category: "Property", name: "Room to walkthrough clip",
    blurb: "A well-lit interior picture, then a smooth camera move through it.",
    steps: [
      { type: "image", aspect: "16:9", prompt: "Interior photo of {{room}}, wide angle, bright natural light, real estate photography, tidy and inviting" },
      { type: "video", from: 0, aspect: "16:9", prompt: "Smooth slow camera glide forward through the room, steady, natural light" }] },
  { id: "fashion-lookbook", cover: "/assets/rita/catwalk.webp", category: "Marketing", name: "Fashion look to runway clip",
    blurb: "A styled outfit picture, then a short walking shot.",
    steps: [
      { type: "image", aspect: "3:4", prompt: "Fashion editorial photo of a model wearing {{outfit}}, full length, studio lighting, magazine quality" },
      { type: "video", from: 0, aspect: "9:16", prompt: "The model walks toward the camera, fabric moving naturally, soft studio light" }] },
  { id: "travel-reel", cover: "/assets/rita/paris-street.webp", category: "Travel", name: "Destination reel",
    blurb: "Three pictures of a place and a moving shot, to cut into a reel.",
    steps: [
      { type: "image", aspect: "9:16", prompt: "{{place}} at golden hour, travel photography, vivid, wide view" },
      { type: "image", aspect: "9:16", prompt: "{{place}}, a detail that locals love, travel photography, close view" },
      { type: "video", from: 0, aspect: "9:16", prompt: "Gentle drone-style move over the scene, light shifting, clouds drifting" }] },
  { id: "ai-try-on", cover: "/assets/rita/casting-anastasia.jpg", category: "Fashion", name: "AI Try-On",
    blurb: "A garment or look on a real-looking model, as an editorial photo, then a short vertical runway clip.",
    steps: [
      { type: "image", aspect: "3:4", prompt: "Clean flat-lay product photo of {{garment}} on a neutral linen background, even soft light, every seam and texture visible" },
      { type: "image", from: 0, aspect: "3:4", prompt: "Fashion editorial photo of {{model}} wearing exactly this garment, full length, natural fit and drape, studio light, magazine quality. Keep the garment's color, cut and details unchanged" },
      { type: "video", from: 1, aspect: "9:16", prompt: "The model walks a runway toward the camera, fabric moving naturally with each step, soft front light, slow steady camera" }] },
  { id: "outfit-swap", cover: "/assets/rita/red-ruffles.webp", category: "Fashion", name: "Outfit Swap",
    blurb: "Keep the same model and pose, change only the outfit, then add gentle fabric motion.",
    steps: [
      { type: "image", aspect: "3:4", prompt: "Fashion portrait of {{model}}, full length, confident pose, plain studio backdrop, editorial light" },
      { type: "image", from: 0, aspect: "3:4", prompt: "The same person, same face, same pose, same background and light, now wearing {{new_outfit}}. Change only the outfit" },
      { type: "video", from: 1, aspect: "9:16", prompt: "Gentle fabric motion as if from a soft breeze, the model holds the pose and breathes, slow push-in" }] },
  { id: "character-lock-3photo", cover: "/assets/rita/mimi-sheet.webp", category: "Casting", name: "Character Sheet (3-Photo Lock)",
    blurb: "A front portrait, a 3/4 profile and a full-body casting card of one person, to reuse as a consistent @element character.",
    steps: [
      { type: "image", aspect: "3:4", prompt: "Casting photo, front portrait of {{character}}, looking straight into the lens, neutral expression, plain light grey backdrop, soft even light, sharp detail" },
      { type: "image", from: 0, aspect: "3:4", prompt: "The same person, same face, hair and makeup, now in a 3/4 editorial profile, head turned left, same backdrop and light" },
      { type: "image", from: 0, aspect: "3:4", prompt: "The same person, full body, standing relaxed, simple fitted clothes, studio casting card, same backdrop and light" }] },
  { id: "turnaround-360", cover: "/assets/previews/video-step1-frame.webp", category: "Casting", name: "360° Turnaround",
    blurb: "A full-body studio reference, then a seamless 360-degree turntable video.",
    steps: [
      { type: "image", aspect: "9:16", prompt: "Full-body studio reference of {{character}} wearing {{outfit}}, standing straight, arms relaxed, seamless white backdrop, even light, no shadows on the floor" },
      { type: "video", from: 0, aspect: "9:16", prompt: "Seamless 360-degree orbital turntable: the camera circles the standing person at a steady pace, same light, the person stays still" }] },
  { id: "editorial-moodboard", cover: "/assets/rita/desert-rose.webp", category: "Campaign", name: "Editorial Moodboard",
    blurb: "A hero campaign frame, a texture close-up and a location shot, all in one art direction.",
    steps: [
      { type: "image", aspect: "4:3", prompt: "Hero campaign photo for {{brand}}: {{concept}}. Strong art direction, editorial fashion photography, cinematic color" },
      { type: "image", from: 0, aspect: "1:1", prompt: "Macro detail close-up of a texture from this campaign (fabric, skin, material), same palette and light" },
      { type: "image", from: 0, aspect: "16:9", prompt: "Ambient location shot that matches this campaign, no people, same palette, same time of day" }] },
  { id: "product-packshot", cover: "/assets/rita/beige-studio.webp", category: "Campaign", name: "Product Packshot",
    blurb: "A crisp hero packshot, the product placed in an editorial campaign scene, then a slow hero reveal.",
    steps: [
      { type: "image", aspect: "1:1", prompt: "Crisp hero packshot of {{product}} on a seamless backdrop, precise soft shadow, every material detail sharp, luxury commercial photography" },
      { type: "image", from: 0, aspect: "3:4", prompt: "The same {{product}} placed in a dramatic editorial campaign scene: {{scene}}. The product stays unchanged and is the hero of the frame" },
      { type: "video", from: 1, aspect: "9:16", prompt: "Slow hero reveal: light sweeps across the product, a gentle camera push-in, subtle atmosphere" }] }
];
