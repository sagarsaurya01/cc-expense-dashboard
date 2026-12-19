// Supabase client — URL + anon key are public by design.
// RLS requires an authenticated session, so the anon key alone can read nothing.
const SUPABASE_URL  = 'https://jcdhvdshjendovmvzufk.supabase.co';
const SUPABASE_ANON = 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImpjZGh2ZHNoamVuZG92bXZ6dWZrIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTc2OTg5NTUsImV4cCI6MjExMzI3NDk1NX0.JnKybDt_DvEhbcQQZId0YwdWxR7-0JPPKhQAUuMHTBo';

const sb = supabase.createClient(SUPABASE_URL, SUPABASE_ANON, {
  auth: { persistSession: true, autoRefreshToken: true }
});
