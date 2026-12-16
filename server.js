/**
 * CareerOrbit — Node.js + Express + MySQL Backend
 * Works locally in VS Code (`node server.js`) and as a Serverless Function on Vercel.
 */

require('dotenv').config();
const express = require('express');
const mysql = require('mysql2/promise');
const cors = require('cors');
const path = require('path');

const app = express();
const PORT = process.env.PORT || 3000;

app.use(cors());
app.use(express.json());
app.use(express.static(__dirname));

// =========================================================================
// 1. MYSQL CONNECTION POOL (Local MySQL or Cloud MySQL on Vercel)
// =========================================================================
const pool = mysql.createPool({
  host: process.env.DB_HOST || 'localhost',
  port: Number(process.env.DB_PORT) || 3306,
  user: process.env.DB_USER || 'root',
  password: process.env.DB_PASSWORD || 'root',
  database: process.env.DB_NAME || 'job_portal_system',
  waitForConnections: true,
  connectionLimit: 10,
  dateStrings: true,
  ssl: process.env.DB_SSL === 'true' ? { rejectUnauthorized: false } : undefined
});

function normalizeBooleans(rows, fields) {
  return rows.map((row) => {
    const copy = { ...row };
    fields.forEach((f) => {
      if (f in copy && copy[f] !== null) copy[f] = Boolean(copy[f]);
    });
    return copy;
  });
}

// =========================================================================
// 2. HEALTH CHECK & BOOTSTRAP (ALL 16 TABLES)
// =========================================================================
app.get('/api/health', async (req, res) => {
  try {
    await pool.query('SELECT 1');
    res.json({ status: 'ok', database: process.env.DB_NAME || 'job_portal_system' });
  } catch (err) {
    res.status(503).json({ status: 'error', error: err.message });
  }
});

app.get('/api/bootstrap', async (req, res) => {
  try {
    const [
      [Users],
      [Job_Seekers],
      [Companies],
      [Recruiters],
      [Categories],
      [Skills],
      [Job_Types],
      [Jobs],
      [Applications],
      [Resumes],
      [Saved_Jobs],
      [Interviews],
      [Notifications],
      [Job_Alerts],
      [Application_Status_History],
      [Company_Reviews]
    ] = await Promise.all([
      pool.query('SELECT user_id, first_name, last_name, email, phone_number, user_role, account_status, email_verified, created_at FROM Users'),
      pool.query('SELECT * FROM Job_Seekers'),
      pool.query('SELECT * FROM Companies'),
      pool.query('SELECT * FROM Recruiters'),
      pool.query('SELECT * FROM Categories ORDER BY display_order ASC'),
      pool.query('SELECT * FROM Skills'),
      pool.query('SELECT * FROM Job_Types'),
      pool.query('SELECT * FROM Jobs ORDER BY job_id DESC'),
      pool.query('SELECT * FROM Applications'),
      pool.query('SELECT * FROM Resumes'),
      pool.query('SELECT * FROM Saved_Jobs'),
      pool.query('SELECT * FROM Interviews'),
      pool.query('SELECT * FROM Notifications ORDER BY notification_id DESC'),
      pool.query('SELECT * FROM Job_Alerts'),
      pool.query('SELECT * FROM Application_Status_History'),
      pool.query('SELECT * FROM Company_Reviews')
    ]);

    res.json({
      Users: normalizeBooleans(Users, ['email_verified']),
      Job_Seekers,
      Companies,
      Recruiters,
      Categories,
      Skills: normalizeBooleans(Skills, ['is_verified']),
      Job_Types: normalizeBooleans(Job_Types, ['is_remote_allowed', 'paid_status']),
      Jobs,
      Applications: normalizeBooleans(Applications, ['interview_required']),
      Resumes: normalizeBooleans(Resumes, ['is_primary']),
      Saved_Jobs: normalizeBooleans(Saved_Jobs, ['notification_enabled']),
      Interviews,
      Notifications: normalizeBooleans(Notifications, ['is_read']),
      Job_Alerts: normalizeBooleans(Job_Alerts, ['is_active']),
      Application_Status_History: normalizeBooleans(Application_Status_History, ['notification_sent']),
      Company_Reviews: normalizeBooleans(Company_Reviews, ['is_anonymous'])
    });
  } catch (err) {
    console.error('Bootstrap error:', err.message);
    res.status(500).json({ error: err.message });
  }
});

// =========================================================================
// 3. AUTH / USER REGISTRATION
// =========================================================================
app.post('/api/users/register', async (req, res) => {
  const { first_name, last_name, email, user_role } = req.body;
  const conn = await pool.getConnection();
  try {
    await conn.beginTransaction();
    const [existing] = await conn.query('SELECT * FROM Users WHERE email = ?', [email]);
    if (existing.length > 0) {
      await conn.commit();
      return res.json({ user: existing[0] });
    }

    const phone = '98' + Math.floor(10000000 + Math.random() * 90000000);
    const role = user_role || 'Job_Seeker';
    const [uRes] = await conn.query(
      `INSERT INTO Users (first_name, last_name, email, password_hash, phone_number, user_role, account_status, email_verified)
       VALUES (?, ?, ?, ?, ?, ?, 'Active', TRUE)`,
      [first_name, last_name, email, 'hash_demo_' + Date.now(), phone, role]
    );
    const userId = uRes.insertId;

    if (role === 'Job_Seeker') {
      const [sRes] = await conn.query(
        `INSERT INTO Job_Seekers (user_id, date_of_birth, gender, current_location, professional_headline, professional_summary, experience_years, highest_qualification, current_salary, expected_salary, availability_status)
         VALUES (?, '2001-06-15', 'Not Specified', 'Mumbai', 'Software Professional', 'Registered via CareerOrbit web portal.', 2, 'Bachelors', 350000, 550000, 'Available')`,
        [userId]
      );
      await conn.query(
        `INSERT INTO Resumes (seeker_id, resume_title, file_name, file_url, file_type, file_size_kb, professional_summary, experience_years, education_details, is_primary, visibility_status)
         VALUES (?, ?, ?, ?, 'PDF', 240, 'Primary resume created on signup.', 2, 'Bachelors Degree', TRUE, 'Visible')`,
        [sRes.insertId, `${first_name} ${last_name} Resume`, `${first_name.toLowerCase()}_resume.pdf`, `https://example.com/resumes/${first_name.toLowerCase()}.pdf`]
      );
    } else {
      const workPhone = '92' + Math.floor(10000000 + Math.random() * 90000000);
      await conn.query(
        `INSERT INTO Recruiters (user_id, company_id, job_title, department, work_email, work_phone, linkedin_url, recruiter_status)
         VALUES (?, 1, 'Talent Partner', 'Hiring', ?, ?, 'https://linkedin.com', 'Active')`,
        [userId, email, workPhone]
      );
    }

    await conn.commit();
    const [created] = await pool.query('SELECT * FROM Users WHERE user_id = ?', [userId]);
    res.status(201).json({ user: created[0] });
  } catch (err) {
    await conn.rollback();
    res.status(500).json({ error: err.message });
  } finally {
    conn.release();
  }
});

// =========================================================================
// 4. JOBS (POST NEW JOB)
// =========================================================================
app.post('/api/jobs', async (req, res) => {
  const {
    company_id, recruiter_id, category_id, job_title, job_description,
    required_skills, job_type, experience_required, salary_min, salary_max, job_location
  } = req.body;
  try {
    const [result] = await pool.query(
      `INSERT INTO Jobs (company_id, recruiter_id, category_id, job_title, job_description, required_skills, job_type, experience_required, qualification_required, salary_min, salary_max, job_location, vacancies, application_deadline, job_status)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Bachelors Degree', ?, ?, ?, 2, '2027-03-31', 'Open')`,
      [company_id, recruiter_id, category_id, job_title, job_description, required_skills, job_type, experience_required, salary_min, salary_max, job_location]
    );
    res.status(201).json({ job_id: result.insertId });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// =========================================================================
// 5. APPLICATIONS (APPLY + STAGE UPDATE)
// =========================================================================
app.post('/api/applications', async (req, res) => {
  const { job_id, seeker_id, user_id, cover_letter, resume_url, expected_salary, notice_period_days } = req.body;
  const conn = await pool.getConnection();
  try {
    await conn.beginTransaction();

    const [jobRows] = await conn.query(
      `SELECT J.job_title, C.company_name, R.user_id AS recruiter_user_id
       FROM Jobs J
       JOIN Companies C ON J.company_id = C.company_id
       JOIN Recruiters R ON J.recruiter_id = R.recruiter_id
       WHERE J.job_id = ?`,
      [job_id]
    );
    if (!jobRows.length) throw new Error('Job not found');
    const { job_title, company_name, recruiter_user_id } = jobRows[0];

    const [uRows] = await conn.query('SELECT first_name, last_name FROM Users WHERE user_id = ?', [user_id]);
    const applicantName = `${uRows[0].first_name} ${uRows[0].last_name}`;

    const [appRes] = await conn.query(
      `INSERT INTO Applications (job_id, seeker_id, application_status, cover_letter, resume_url, expected_salary, notice_period_days, interview_required, application_source)
       VALUES (?, ?, 'Pending', ?, ?, ?, ?, FALSE, 'Website')`,
      [job_id, seeker_id, cover_letter, resume_url, expected_salary, notice_period_days]
    );
    const applicationId = appRes.insertId;

    await conn.query(
      `INSERT INTO Application_Status_History (application_id, changed_by, previous_status, new_status, change_reason, change_source, remarks, notification_sent)
       VALUES (?, ?, NULL, 'Pending', 'Candidate submitted a new job application.', 'System', 'Application received successfully.', TRUE)`,
      [applicationId, recruiter_user_id]
    );

    await conn.query(
      `INSERT INTO Notifications (user_id, application_id, notification_title, notification_message, notification_type, delivery_channel, is_read, priority_level, notification_status)
       VALUES
       (?, ?, 'Application Submitted', ?, 'Application', 'In-App', FALSE, 'Medium', 'Sent'),
       (?, ?, 'Candidate Application Received', ?, 'Application', 'In-App', FALSE, 'Medium', 'Sent')`,
      [
        user_id, applicationId, `Your application for ${job_title} at ${company_name} has been submitted.`,
        recruiter_user_id, applicationId, `${applicantName} applied for ${job_title}.`
      ]
    );

    await conn.commit();
    res.status(201).json({ application_id: applicationId });
  } catch (err) {
    await conn.rollback();
    res.status(500).json({ error: err.message });
  } finally {
    conn.release();
  }
});

app.patch('/api/applications/:id/stage', async (req, res) => {
  const applicationId = Number(req.params.id);
  const { new_status, changed_by } = req.body;
  const conn = await pool.getConnection();
  try {
    await conn.beginTransaction();

    const [rows] = await conn.query(
      `SELECT A.application_status, J.job_title, C.company_name, JS.user_id AS seeker_user_id
       FROM Applications A
       JOIN Jobs J ON A.job_id = J.job_id
       JOIN Companies C ON J.company_id = C.company_id
       JOIN Job_Seekers JS ON A.seeker_id = JS.seeker_id
       WHERE A.application_id = ?`,
      [applicationId]
    );
    if (!rows.length) throw new Error('Application not found');
    const { application_status: prevStatus, job_title, company_name, seeker_user_id } = rows[0];
    const feedback = `Stage updated to ${new_status} by ${company_name}.`;

    await conn.query(
      'UPDATE Applications SET application_status = ?, recruiter_feedback = ? WHERE application_id = ?',
      [new_status, feedback, applicationId]
    );

    await conn.query(
      `INSERT INTO Application_Status_History (application_id, changed_by, previous_status, new_status, change_reason, change_source, remarks, notification_sent)
       VALUES (?, ?, ?, ?, ?, 'Recruiter', ?, TRUE)`,
      [applicationId, changed_by, prevStatus, new_status, `Recruiter moved application from ${prevStatus} to ${new_status}.`, feedback]
    );

    await conn.query(
      `INSERT INTO Notifications (user_id, application_id, notification_title, notification_message, notification_type, delivery_channel, is_read, priority_level, notification_status)
       VALUES (?, ?, ?, ?, 'Application', 'In-App', FALSE, 'High', 'Sent')`,
      [seeker_user_id, applicationId, `Application ${new_status}`, `Your application for ${job_title} at ${company_name} is now ${new_status}.`]
    );

    await conn.commit();
    res.json({ ok: true });
  } catch (err) {
    await conn.rollback();
    res.status(500).json({ error: err.message });
  } finally {
    conn.release();
  }
});

// =========================================================================
// 6. INTERVIEWS, SAVED JOBS, REVIEWS, PROFILE, ALERTS, NOTIFICATIONS
// =========================================================================
app.post('/api/interviews', async (req, res) => {
  const { application_id, recruiter_id, interview_round, interview_mode, interview_date, interview_duration, location_or_link } = req.body;
  const conn = await pool.getConnection();
  try {
    await conn.beginTransaction();
    const isOnline = interview_mode === 'Online';
    const type = interview_round.includes('HR') ? 'HR' : 'Technical';

    const [ivRes] = await conn.query(
      `INSERT INTO Interviews (application_id, recruiter_id, interview_round, interview_type, interview_mode, interview_date, interview_duration, interview_location, meeting_link, interview_status, interview_result)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Scheduled', 'Pending')`,
      [application_id, recruiter_id, interview_round, type, interview_mode, interview_date, interview_duration, isOnline ? null : location_or_link, isOnline ? location_or_link : null]
    );

    await conn.query(
      `UPDATE Applications SET interview_required = TRUE, application_status = IF(application_status = 'Pending', 'Shortlisted', application_status) WHERE application_id = ?`,
      [application_id]
    );

    const [rows] = await conn.query(
      `SELECT J.job_title, JS.user_id AS seeker_user_id
       FROM Applications A
       JOIN Jobs J ON A.job_id = J.job_id
       JOIN Job_Seekers JS ON A.seeker_id = JS.seeker_id
       WHERE A.application_id = ?`,
      [application_id]
    );
    if (rows.length) {
      await conn.query(
        `INSERT INTO Notifications (user_id, application_id, notification_title, notification_message, notification_type, delivery_channel, is_read, priority_level, notification_status)
         VALUES (?, ?, 'Interview Scheduled', ?, 'Interview', 'In-App', FALSE, 'High', 'Sent')`,
        [rows[0].seeker_user_id, application_id, `${interview_round} scheduled on ${interview_date} for ${rows[0].job_title}.`]
      );
    }

    await conn.commit();
    res.status(201).json({ interview_id: ivRes.insertId });
  } catch (err) {
    await conn.rollback();
    res.status(500).json({ error: err.message });
  } finally {
    conn.release();
  }
});

app.post('/api/saved-jobs/toggle', async (req, res) => {
  const { seeker_id, job_id } = req.body;
  try {
    const [existing] = await pool.query('SELECT saved_job_id, saved_status FROM Saved_Jobs WHERE seeker_id = ? AND job_id = ?', [seeker_id, job_id]);
    if (existing.length) {
      const nextStatus = existing[0].saved_status === 'Active' ? 'Removed' : 'Active';
      await pool.query('UPDATE Saved_Jobs SET saved_status = ? WHERE saved_job_id = ?', [nextStatus, existing[0].saved_job_id]);
      return res.json({ saved_status: nextStatus });
    }
    const [ins] = await pool.query(
      `INSERT INTO Saved_Jobs (seeker_id, job_id, reminder_date, notes, priority_level, notification_enabled, saved_status)
       VALUES (?, ?, '2026-12-28', 'Bookmarked from CareerOrbit.', 'High', TRUE, 'Active')`,
      [seeker_id, job_id]
    );
    res.status(201).json({ saved_job_id: ins.insertId, saved_status: 'Active' });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

app.post('/api/reviews', async (req, res) => {
  const {
    company_id, seeker_id, application_id, overall_rating,
    work_environment_rating, management_rating, salary_benefits_rating,
    review_title, review_description, is_anonymous
  } = req.body;
  try {
    const [ins] = await pool.query(
      `INSERT INTO Company_Reviews (company_id, seeker_id, application_id, overall_rating, work_environment_rating, management_rating, salary_benefits_rating, review_title, review_description, employment_status, is_anonymous, review_status)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Applicant', ?, 'Published')
       ON DUPLICATE KEY UPDATE overall_rating = VALUES(overall_rating), review_title = VALUES(review_title), review_description = VALUES(review_description)`,
      [company_id, seeker_id, application_id, overall_rating, work_environment_rating, management_rating, salary_benefits_rating, review_title, review_description, Boolean(is_anonymous)]
    );
    res.status(201).json({ review_id: ins.insertId });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

app.put('/api/seekers/:id', async (req, res) => {
  const seekerId = Number(req.params.id);
  const { professional_headline, current_location, expected_salary, availability_status, professional_summary } = req.body;
  try {
    await pool.query(
      `UPDATE Job_Seekers SET professional_headline = ?, current_location = ?, expected_salary = ?, availability_status = ?, professional_summary = ? WHERE seeker_id = ?`,
      [professional_headline, current_location, expected_salary, availability_status, professional_summary, seekerId]
    );
    res.json({ ok: true });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

app.post('/api/alerts', async (req, res) => {
  const { seeker_id, alert_name, preferred_location, minimum_salary, maximum_salary } = req.body;
  try {
    const [ins] = await pool.query(
      `INSERT INTO Job_Alerts (seeker_id, category_id, job_type_id, alert_name, preferred_location, minimum_salary, maximum_salary, experience_level, alert_frequency, is_active)
       VALUES (?, 1, 5, ?, ?, ?, ?, '1-3 Years', 'Daily', TRUE)`,
      [seeker_id, alert_name, preferred_location, minimum_salary, maximum_salary]
    );
    res.status(201).json({ alert_id: ins.insertId });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

app.patch('/api/alerts/:id/toggle', async (req, res) => {
  try {
    await pool.query('UPDATE Job_Alerts SET is_active = NOT is_active WHERE alert_id = ?', [Number(req.params.id)]);
    res.json({ ok: true });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

app.patch('/api/notifications/read', async (req, res) => {
  const { user_id, notification_id } = req.body;
  try {
    if (notification_id) {
      await pool.query('UPDATE Notifications SET is_read = TRUE, read_at = NOW() WHERE notification_id = ?', [notification_id]);
    } else if (user_id) {
      await pool.query('UPDATE Notifications SET is_read = TRUE, read_at = NOW() WHERE user_id = ?', [user_id]);
    }
    res.json({ ok: true });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// Fallback: serve index.html for root requests
app.get('/', (req, res) => {
  res.sendFile(path.join(__dirname, 'index.html'));
});

// Run locally when executed via `node server.js`; export `app` for Vercel Serverless
if (require.main === module) {
  app.listen(PORT, () => {
    console.log(`CareerOrbit Full-Stack Server running at http://localhost:${PORT}`);
  });
}

module.exports = app;