/*M!999999\- enable the sandbox mode */ 
-- MariaDB dump 10.20-13.1.2-MariaDB, for Win64 (AMD64)
--
-- Host: 127.0.0.1    Database: ojt_manager
-- ------------------------------------------------------
-- Server version	13.1.2-MariaDB

SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT;
SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS;
SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION;
SET NAMES utf8mb4;
SET @OLD_TIME_ZONE=@@TIME_ZONE;
SET TIME_ZONE='+00:00';
SET @OLD_UNIQUE_CHECKS=@@UNIQUE_CHECKS, UNIQUE_CHECKS=0;
SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0;
SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO';
/*M!100616 SET @OLD_NOTE_VERBOSITY=@@NOTE_VERBOSITY, NOTE_VERBOSITY=0 */;

--
-- Table structure for table `app_attendance`
--

DROP TABLE IF EXISTS `app_attendance`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `app_attendance` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `work_date` date NOT NULL,
  `clock_in` datetime(6) DEFAULT NULL,
  `clock_out` datetime(6) DEFAULT NULL,
  `break_deduction_minutes` int(10) unsigned NOT NULL CHECK (`break_deduction_minutes` >= 0),
  `status` varchar(20) NOT NULL,
  `reviewed_at` datetime(6) DEFAULT NULL,
  `remarks` longtext NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `reviewed_by_id` int(11) DEFAULT NULL,
  `placement_id` bigint(20) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `unique_attendance_per_placement_date` (`placement_id`,`work_date`),
  KEY `app_attendance_reviewed_by_id_457e1657_fk_auth_user_id` (`reviewed_by_id`),
  CONSTRAINT `app_attendance_placement_id_4d00e6f2_fk_app_inter` FOREIGN KEY (`placement_id`) REFERENCES `app_internshipplacement` (`id`),
  CONSTRAINT `app_attendance_reviewed_by_id_457e1657_fk_auth_user_id` FOREIGN KEY (`reviewed_by_id`) REFERENCES `auth_user` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=14 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `app_attendance`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `app_attendance` WRITE;
ALTER TABLE `app_attendance` DISABLE KEYS;
INSERT INTO `app_attendance` VALUES
(1,'2026-12-03','2026-12-03 00:00:00.000000','2026-12-03 08:00:00.000000',30,'approved','2026-12-11 10:08:47.915467','Synthetic local integration-test record.','2026-12-11 10:08:47.920212',4,1),
(2,'2026-12-04','2026-12-04 00:00:00.000000','2026-12-04 08:00:00.000000',0,'approved','2026-12-11 10:08:47.915467','Synthetic local integration-test record.','2026-12-11 10:08:47.934466',4,1),
(3,'2026-12-07','2026-12-07 00:00:00.000000','2026-12-07 08:00:00.000000',0,'approved','2026-12-11 14:26:06.107518','Gay gay homosexual gay','2026-12-11 10:08:47.940479',4,1),
(4,'2026-12-08','2026-12-08 00:00:00.000000','2026-12-08 08:00:00.000000',0,'approved','2026-12-11 10:08:47.915467','Synthetic local integration-test record.','2026-12-11 10:08:47.949093',4,1),
(5,'2026-12-09','2026-12-09 00:00:00.000000','2026-12-09 08:00:00.000000',0,'rejected','2026-12-11 10:08:47.915467','Synthetic local integration-test record.','2026-12-11 10:08:47.961124',4,1),
(6,'2026-12-10','2026-12-10 00:00:00.000000','2026-12-10 08:00:00.000000',0,'approved','2026-12-11 10:08:47.915467','Synthetic local integration-test record.','2026-12-11 10:08:47.968175',4,1),
(7,'2026-11-25','2026-11-25 00:00:00.000000','2026-11-25 08:00:00.000000',0,'approved','2026-12-11 10:49:37.949836','[LOCAL DEMO - INTEGRATION TEST] Reviewed for local demonstration.','2026-12-11 10:49:37.939869',4,1),
(8,'2026-11-26','2026-11-26 00:00:00.000000','2026-11-26 08:00:00.000000',0,'approved','2026-12-11 10:49:37.970572','[LOCAL DEMO - INTEGRATION TEST] Reviewed for local demonstration.','2026-12-11 10:49:37.961528',4,1),
(9,'2026-11-27','2026-11-27 00:00:00.000000','2026-11-27 08:00:00.000000',0,'approved','2026-12-11 14:25:55.480153','He is kinda gay','2026-12-11 10:49:37.982183',4,1),
(10,'2026-11-30','2026-11-30 00:00:00.000000','2026-11-30 08:00:00.000000',0,'approved','2026-12-11 10:49:37.991875','[LOCAL DEMO - INTEGRATION TEST] Reviewed for local demonstration.','2026-12-11 10:49:37.986698',4,1),
(11,'2026-12-01','2026-12-01 00:00:00.000000','2026-12-01 08:00:00.000000',0,'rejected','2026-12-11 10:49:38.001176','[LOCAL DEMO - INTEGRATION TEST] Rejected for demonstration purposes.','2026-12-11 10:49:37.996653',4,1),
(12,'2026-12-02','2026-12-02 00:00:00.000000','2026-12-02 08:00:00.000000',0,'approved','2026-12-11 10:49:38.017910','[LOCAL DEMO - INTEGRATION TEST] Reviewed for local demonstration.','2026-12-11 10:49:38.012535',4,1),
(13,'2026-12-11','2026-12-11 12:28:04.263669',NULL,0,'pending',NULL,'','2026-12-11 12:28:04.294283',NULL,1);
ALTER TABLE `app_attendance` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;

--
-- Table structure for table `app_attendancecorrection`
--

DROP TABLE IF EXISTS `app_attendancecorrection`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `app_attendancecorrection` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `proposed_clock_in` datetime(6) DEFAULT NULL,
  `proposed_clock_out` datetime(6) DEFAULT NULL,
  `reason` longtext NOT NULL,
  `status` varchar(20) NOT NULL,
  `review_comment` longtext NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `reviewed_at` datetime(6) DEFAULT NULL,
  `attendance_id` bigint(20) NOT NULL,
  `requested_by_id` int(11) NOT NULL,
  `reviewed_by_id` int(11) DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `app_attendancecorrec_attendance_id_b90f2f74_fk_app_atten` (`attendance_id`),
  KEY `app_attendancecorrec_requested_by_id_5e7692b2_fk_auth_user` (`requested_by_id`),
  KEY `app_attendancecorrection_reviewed_by_id_8d58ab32_fk_auth_user_id` (`reviewed_by_id`),
  CONSTRAINT `app_attendancecorrec_attendance_id_b90f2f74_fk_app_atten` FOREIGN KEY (`attendance_id`) REFERENCES `app_attendance` (`id`),
  CONSTRAINT `app_attendancecorrec_requested_by_id_5e7692b2_fk_auth_user` FOREIGN KEY (`requested_by_id`) REFERENCES `auth_user` (`id`),
  CONSTRAINT `app_attendancecorrection_reviewed_by_id_8d58ab32_fk_auth_user_id` FOREIGN KEY (`reviewed_by_id`) REFERENCES `auth_user` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `app_attendancecorrection`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `app_attendancecorrection` WRITE;
ALTER TABLE `app_attendancecorrection` DISABLE KEYS;
ALTER TABLE `app_attendancecorrection` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;

--
-- Table structure for table `app_auditlog`
--

DROP TABLE IF EXISTS `app_auditlog`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `app_auditlog` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `action` varchar(100) NOT NULL,
  `entity` varchar(100) NOT NULL,
  `object_id` varchar(100) NOT NULL,
  `details` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL CHECK (json_valid(`details`)),
  `created_at` datetime(6) NOT NULL,
  `actor_id` int(11) DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `app_auditlog_actor_id_29250c61_fk_auth_user_id` (`actor_id`),
  CONSTRAINT `app_auditlog_actor_id_29250c61_fk_auth_user_id` FOREIGN KEY (`actor_id`) REFERENCES `auth_user` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=3 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `app_auditlog`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `app_auditlog` WRITE;
ALTER TABLE `app_auditlog` DISABLE KEYS;
INSERT INTO `app_auditlog` VALUES
(1,'milestone_submission.graded','MilestoneSubmission','1','{\"milestone_id\": 1, \"student_id\": 3, \"attempt_number\": 1, \"previous_status\": \"pending\", \"decision\": \"approved\", \"score\": \"92.50\", \"maximum_score\": \"100.00\"}','2026-12-11 10:08:48.091126',5),
(2,'milestone_submission.graded','MilestoneSubmission','3','{\"milestone_id\": 3, \"student_id\": 3, \"attempt_number\": 1, \"previous_status\": \"pending\", \"decision\": \"revision_requested\", \"score\": null, \"maximum_score\": null}','2026-12-11 10:08:48.156408',5);
ALTER TABLE `app_auditlog` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;

--
-- Table structure for table `app_dailylog`
--

DROP TABLE IF EXISTS `app_dailylog`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `app_dailylog` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `work_date` date NOT NULL,
  `task_description` longtext NOT NULL,
  `status` varchar(20) NOT NULL,
  `reviewer_remarks` longtext NOT NULL,
  `reviewed_at` datetime(6) DEFAULT NULL,
  `created_at` datetime(6) NOT NULL,
  `reviewed_by_id` int(11) DEFAULT NULL,
  `placement_id` bigint(20) NOT NULL,
  `attendance_id` bigint(20) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `unique_daily_log_per_placement_date` (`placement_id`,`work_date`),
  UNIQUE KEY `attendance_id` (`attendance_id`),
  KEY `app_dailylog_reviewed_by_id_ec43d267_fk_auth_user_id` (`reviewed_by_id`),
  CONSTRAINT `app_dailylog_attendance_id_727924a0_fk_app_attendance_id` FOREIGN KEY (`attendance_id`) REFERENCES `app_attendance` (`id`),
  CONSTRAINT `app_dailylog_placement_id_f62be13e_fk_app_internshipplacement_id` FOREIGN KEY (`placement_id`) REFERENCES `app_internshipplacement` (`id`),
  CONSTRAINT `app_dailylog_reviewed_by_id_ec43d267_fk_auth_user_id` FOREIGN KEY (`reviewed_by_id`) REFERENCES `auth_user` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=13 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `app_dailylog`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `app_dailylog` WRITE;
ALTER TABLE `app_dailylog` DISABLE KEYS;
INSERT INTO `app_dailylog` VALUES
(1,'2026-12-03','Completed orientation and workplace safety briefing.','approved','Synthetic local demonstration review.','2026-12-11 10:08:47.915467','2026-12-11 10:08:47.924233',4,1,1),
(2,'2026-12-04','Assisted with department operations and documentation.','approved','Synthetic local demonstration review.','2026-12-11 10:08:47.915467','2026-12-11 10:08:47.934466',4,1,2),
(3,'2026-12-07','Prepared an initial task summary for mentor review.','pending','',NULL,'2026-12-11 10:08:47.942493',NULL,1,3),
(4,'2026-12-08','Completed a supervised technical task.','approved','','2026-12-11 14:35:19.086377','2026-12-11 10:08:47.953082',4,1,4),
(5,'2026-12-09','Demonstration record for rejected attendance handling.','rejected','Synthetic local demonstration review.','2026-12-11 10:08:47.915467','2026-12-11 10:08:47.962135',4,1,5),
(6,'2026-12-10','Updated project records and completed the daily checklist.','approved','Synthetic local demonstration review.','2026-12-11 10:08:47.915467','2026-12-11 10:08:47.968175',4,1,6),
(7,'2026-11-25','Completed orientation and workplace safety briefing.','approved','[LOCAL DEMO - INTEGRATION TEST] Reviewed for local demonstration.','2026-12-11 10:49:37.954838','2026-12-11 10:49:37.942870',4,1,7),
(8,'2026-11-26','Assisted with assigned department operations and documentation.','approved','[LOCAL DEMO - INTEGRATION TEST] Reviewed for local demonstration.','2026-12-11 10:49:37.977625','2026-12-11 10:49:37.963530',4,1,8),
(9,'2026-11-27','Prepared an initial task summary for mentor review.','pending','',NULL,'2026-12-11 10:49:37.983182',NULL,1,9),
(10,'2026-11-30','Completed a supervised technical task.','pending','',NULL,'2026-12-11 10:49:37.987706',NULL,1,10),
(11,'2026-12-01','Synthetic rejected-record example for local testing.','rejected','[LOCAL DEMO - INTEGRATION TEST] Rejected for demonstration purposes.','2026-12-11 10:49:38.007241','2026-12-11 10:49:37.997666',4,1,11),
(12,'2026-12-02','Updated project documentation and completed the daily checklist.','approved','[LOCAL DEMO - INTEGRATION TEST] Reviewed for local demonstration.','2026-12-11 10:49:38.022373','2026-12-11 10:49:38.013549',4,1,12);
ALTER TABLE `app_dailylog` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;

--
-- Table structure for table `app_evaluation`
--

DROP TABLE IF EXISTS `app_evaluation`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `app_evaluation` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `evaluation_type` varchar(20) NOT NULL,
  `period_start` date DEFAULT NULL,
  `period_end` date DEFAULT NULL,
  `final_grade` decimal(5,2) DEFAULT NULL,
  `comments` longtext NOT NULL,
  `status` varchar(20) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  `evaluator_id` int(11) NOT NULL,
  `placement_id` bigint(20) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `app_evaluation_evaluator_id_607dfe4f_fk_auth_user_id` (`evaluator_id`),
  KEY `app_evaluation_placement_id_4b5e0647_fk_app_inter` (`placement_id`),
  CONSTRAINT `app_evaluation_evaluator_id_607dfe4f_fk_auth_user_id` FOREIGN KEY (`evaluator_id`) REFERENCES `auth_user` (`id`),
  CONSTRAINT `app_evaluation_placement_id_4b5e0647_fk_app_inter` FOREIGN KEY (`placement_id`) REFERENCES `app_internshipplacement` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `app_evaluation`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `app_evaluation` WRITE;
ALTER TABLE `app_evaluation` DISABLE KEYS;
ALTER TABLE `app_evaluation` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;

--
-- Table structure for table `app_evaluationcriterion`
--

DROP TABLE IF EXISTS `app_evaluationcriterion`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `app_evaluationcriterion` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `evaluator_role` varchar(30) NOT NULL,
  `name` varchar(150) NOT NULL,
  `description` longtext NOT NULL,
  `weight` decimal(5,2) NOT NULL,
  `maximum_score` decimal(5,2) NOT NULL,
  `is_active` tinyint(1) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `unique_evaluation_criterion_per_role` (`evaluator_role`,`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `app_evaluationcriterion`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `app_evaluationcriterion` WRITE;
ALTER TABLE `app_evaluationcriterion` DISABLE KEYS;
ALTER TABLE `app_evaluationcriterion` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;

--
-- Table structure for table `app_evaluationscore`
--

DROP TABLE IF EXISTS `app_evaluationscore`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `app_evaluationscore` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `score` decimal(5,2) NOT NULL,
  `remarks` longtext NOT NULL,
  `criterion_id` bigint(20) NOT NULL,
  `evaluation_id` bigint(20) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `unique_score_per_evaluation_criterion` (`evaluation_id`,`criterion_id`),
  KEY `app_evaluationscore_criterion_id_97234ab1_fk_app_evalu` (`criterion_id`),
  CONSTRAINT `app_evaluationscore_criterion_id_97234ab1_fk_app_evalu` FOREIGN KEY (`criterion_id`) REFERENCES `app_evaluationcriterion` (`id`),
  CONSTRAINT `app_evaluationscore_evaluation_id_7521688d_fk_app_evaluation_id` FOREIGN KEY (`evaluation_id`) REFERENCES `app_evaluation` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `app_evaluationscore`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `app_evaluationscore` WRITE;
ALTER TABLE `app_evaluationscore` DISABLE KEYS;
ALTER TABLE `app_evaluationscore` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;

--
-- Table structure for table `app_internshipplacement`
--

DROP TABLE IF EXISTS `app_internshipplacement`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `app_internshipplacement` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `required_hours` decimal(7,2) NOT NULL,
  `start_date` date NOT NULL,
  `end_date` date DEFAULT NULL,
  `status` varchar(20) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `faculty_adviser_id` int(11) NOT NULL,
  `industry_mentor_id` int(11) NOT NULL,
  `student_id` int(11) NOT NULL,
  `organization_id` bigint(20) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `app_internshipplacem_faculty_adviser_id_c8c39855_fk_auth_user` (`faculty_adviser_id`),
  KEY `app_internshipplacem_industry_mentor_id_08b6626b_fk_auth_user` (`industry_mentor_id`),
  KEY `app_internshipplacement_student_id_fc460831_fk_auth_user_id` (`student_id`),
  KEY `app_internshipplacem_organization_id_34025da7_fk_app_organ` (`organization_id`),
  CONSTRAINT `app_internshipplacem_faculty_adviser_id_c8c39855_fk_auth_user` FOREIGN KEY (`faculty_adviser_id`) REFERENCES `auth_user` (`id`),
  CONSTRAINT `app_internshipplacem_industry_mentor_id_08b6626b_fk_auth_user` FOREIGN KEY (`industry_mentor_id`) REFERENCES `auth_user` (`id`),
  CONSTRAINT `app_internshipplacem_organization_id_34025da7_fk_app_organ` FOREIGN KEY (`organization_id`) REFERENCES `app_organization` (`id`),
  CONSTRAINT `app_internshipplacement_student_id_fc460831_fk_auth_user_id` FOREIGN KEY (`student_id`) REFERENCES `auth_user` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `app_internshipplacement`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `app_internshipplacement` WRITE;
ALTER TABLE `app_internshipplacement` DISABLE KEYS;
INSERT INTO `app_internshipplacement` VALUES
(1,100.00,'2026-11-11','2027-02-09','active','2026-12-11 09:48:25.992113',5,4,3,1);
ALTER TABLE `app_internshipplacement` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;

--
-- Table structure for table `app_milestone`
--

DROP TABLE IF EXISTS `app_milestone`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `app_milestone` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `title` varchar(150) NOT NULL,
  `description` longtext NOT NULL,
  `due_date` date DEFAULT NULL,
  `status` varchar(20) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `created_by_id` int(11) NOT NULL,
  `placement_id` bigint(20) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `app_milestone_created_by_id_41f9dea1_fk_auth_user_id` (`created_by_id`),
  KEY `app_milestone_placement_id_d85d3757_fk_app_inter` (`placement_id`),
  CONSTRAINT `app_milestone_created_by_id_41f9dea1_fk_auth_user_id` FOREIGN KEY (`created_by_id`) REFERENCES `auth_user` (`id`),
  CONSTRAINT `app_milestone_placement_id_d85d3757_fk_app_inter` FOREIGN KEY (`placement_id`) REFERENCES `app_internshipplacement` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=5 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `app_milestone`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `app_milestone` WRITE;
ALTER TABLE `app_milestone` DISABLE KEYS;
INSERT INTO `app_milestone` VALUES
(1,'Weekly Learning Reflection','Summarize completed work, skills practiced, and lessons learned.','2026-12-06','completed','2026-12-11 10:08:48.055253',5,1),
(2,'Technical Skills Demonstration','Submit evidence of a supervised technical task and its outcome.','2026-12-18','open','2026-12-11 10:08:48.104668',5,1),
(3,'Capstone Proposal','Submit the proposed capstone scope, objectives, and initial plan.','2026-12-25','open','2026-12-11 10:08:48.127801',5,1),
(4,'Fuck You Dumb Bitch','Die','2026-12-31','open','2026-12-11 14:45:20.798728',5,1);
ALTER TABLE `app_milestone` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;

--
-- Table structure for table `app_milestonesubmission`
--

DROP TABLE IF EXISTS `app_milestonesubmission`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `app_milestonesubmission` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `document` varchar(100) NOT NULL,
  `submission_notes` longtext NOT NULL,
  `status` varchar(25) NOT NULL,
  `feedback` longtext NOT NULL,
  `submitted_at` datetime(6) NOT NULL,
  `reviewed_at` datetime(6) DEFAULT NULL,
  `milestone_id` bigint(20) NOT NULL,
  `reviewed_by_id` int(11) DEFAULT NULL,
  `submitted_by_id` int(11) NOT NULL,
  `attempt_number` int(10) unsigned NOT NULL CHECK (`attempt_number` >= 0),
  `file_size_bytes` bigint(20) unsigned NOT NULL CHECK (`file_size_bytes` >= 0),
  `original_filename` varchar(255) NOT NULL,
  `previous_submission_id` bigint(20) DEFAULT NULL,
  `maximum_score` decimal(7,2) DEFAULT NULL,
  `score` decimal(7,2) DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `unique_milestone_submission_attempt` (`milestone_id`,`submitted_by_id`,`attempt_number`),
  KEY `app_milestonesubmission_reviewed_by_id_98b2e530_fk_auth_user_id` (`reviewed_by_id`),
  KEY `app_milestonesubmission_submitted_by_id_edc2846a_fk_auth_user_id` (`submitted_by_id`),
  KEY `app_milestonesubmiss_previous_submission__de62cb6b_fk_app_miles` (`previous_submission_id`),
  KEY `msub_history_idx` (`milestone_id`,`submitted_at`),
  CONSTRAINT `app_milestonesubmiss_milestone_id_22dc2b1c_fk_app_miles` FOREIGN KEY (`milestone_id`) REFERENCES `app_milestone` (`id`),
  CONSTRAINT `app_milestonesubmiss_previous_submission__de62cb6b_fk_app_miles` FOREIGN KEY (`previous_submission_id`) REFERENCES `app_milestonesubmission` (`id`),
  CONSTRAINT `app_milestonesubmission_reviewed_by_id_98b2e530_fk_auth_user_id` FOREIGN KEY (`reviewed_by_id`) REFERENCES `auth_user` (`id`),
  CONSTRAINT `app_milestonesubmission_submitted_by_id_edc2846a_fk_auth_user_id` FOREIGN KEY (`submitted_by_id`) REFERENCES `auth_user` (`id`),
  CONSTRAINT `milestone_submission_attempt_positive` CHECK (`attempt_number` >= 1),
  CONSTRAINT `msub_score_pair_ck` CHECK (`maximum_score` is null and `score` is null or `maximum_score` is not null and `score` is not null and `score` >= 0 and `maximum_score` > 0 and `score` <= `maximum_score`)
) ENGINE=InnoDB AUTO_INCREMENT=5 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `app_milestonesubmission`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `app_milestonesubmission` WRITE;
ALTER TABLE `app_milestonesubmission` DISABLE KEYS;
INSERT INTO `app_milestonesubmission` VALUES
(1,'','Synthetic demonstration submission: completed orientation, documented assigned activities, and summarized learning outcomes.','approved','Approved for the local integration demonstration.','2026-12-11 10:08:48.071515','2026-12-11 10:08:48.086785',1,5,3,1,0,'',NULL,100.00,92.50),
(2,'','Synthetic demonstration submission awaiting Faculty Adviser review.','pending','','2026-12-11 10:08:48.118725',NULL,2,NULL,3,1,0,'',NULL,NULL,NULL),
(3,'','Initial synthetic capstone proposal submission.','revision_requested','Please make the project scope, objectives, and expected deliverables more specific.','2026-12-11 10:08:48.139765','2026-12-11 10:08:48.156408',3,5,3,1,0,'',NULL,NULL,NULL),
(4,'','Revised synthetic capstone proposal addressing the Adviser\'s requested corrections.','pending','','2026-12-11 10:08:48.163891',NULL,3,NULL,3,2,0,'',3,NULL,NULL);
ALTER TABLE `app_milestonesubmission` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;

--
-- Table structure for table `app_organization`
--

DROP TABLE IF EXISTS `app_organization`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `app_organization` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `name` varchar(200) NOT NULL,
  `address` longtext NOT NULL,
  `contact_person` varchar(150) NOT NULL,
  `contact_email` varchar(254) NOT NULL,
  `contact_number` varchar(25) NOT NULL,
  `is_active` tinyint(1) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `name` (`name`)
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `app_organization`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `app_organization` WRITE;
ALTER TABLE `app_organization` DISABLE KEYS;
INSERT INTO `app_organization` VALUES
(1,'OJT Manager Local Test Organization','','','','',1,'2026-12-11 09:48:25.939571');
ALTER TABLE `app_organization` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;

--
-- Table structure for table `app_systemsetting`
--

DROP TABLE IF EXISTS `app_systemsetting`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `app_systemsetting` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `key` varchar(100) NOT NULL,
  `value` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL CHECK (json_valid(`value`)),
  `description` longtext NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  `updated_by_id` int(11) DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `key` (`key`),
  KEY `app_systemsetting_updated_by_id_b0c369b5_fk_auth_user_id` (`updated_by_id`),
  CONSTRAINT `app_systemsetting_updated_by_id_b0c369b5_fk_auth_user_id` FOREIGN KEY (`updated_by_id`) REFERENCES `auth_user` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `app_systemsetting`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `app_systemsetting` WRITE;
ALTER TABLE `app_systemsetting` DISABLE KEYS;
ALTER TABLE `app_systemsetting` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;

--
-- Table structure for table `app_userprofile`
--

DROP TABLE IF EXISTS `app_userprofile`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `app_userprofile` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `role` varchar(30) NOT NULL,
  `contact_number` varchar(25) NOT NULL,
  `user_id` int(11) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `user_id` (`user_id`),
  CONSTRAINT `app_userprofile_user_id_370bd89d_fk_auth_user_id` FOREIGN KEY (`user_id`) REFERENCES `auth_user` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=6 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `app_userprofile`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `app_userprofile` WRITE;
ALTER TABLE `app_userprofile` DISABLE KEYS;
INSERT INTO `app_userprofile` VALUES
(1,'system_admin','',2),
(2,'student','',3),
(3,'industry_mentor','',4),
(4,'faculty_adviser','',5),
(5,'system_admin','',6);
ALTER TABLE `app_userprofile` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;

--
-- Table structure for table `app_weeklyreport`
--

DROP TABLE IF EXISTS `app_weeklyreport`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `app_weeklyreport` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `week_start` date NOT NULL,
  `week_end` date NOT NULL,
  `pdf_file` varchar(100) NOT NULL,
  `status` varchar(25) NOT NULL,
  `reviewer_remarks` longtext NOT NULL,
  `uploaded_at` datetime(6) NOT NULL,
  `reviewed_at` datetime(6) DEFAULT NULL,
  `placement_id` bigint(20) NOT NULL,
  `reviewed_by_id` int(11) DEFAULT NULL,
  `file_size_bytes` bigint(20) unsigned NOT NULL CHECK (`file_size_bytes` >= 0),
  PRIMARY KEY (`id`),
  UNIQUE KEY `unique_weekly_report_per_placement` (`placement_id`,`week_start`),
  KEY `app_weeklyreport_reviewed_by_id_7e704c78_fk_auth_user_id` (`reviewed_by_id`),
  CONSTRAINT `app_weeklyreport_placement_id_1e52c0b2_fk_app_inter` FOREIGN KEY (`placement_id`) REFERENCES `app_internshipplacement` (`id`),
  CONSTRAINT `app_weeklyreport_reviewed_by_id_7e704c78_fk_auth_user_id` FOREIGN KEY (`reviewed_by_id`) REFERENCES `auth_user` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=5 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `app_weeklyreport`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `app_weeklyreport` WRITE;
ALTER TABLE `app_weeklyreport` DISABLE KEYS;
INSERT INTO `app_weeklyreport` VALUES
(1,'2026-11-16','2026-11-22','weekly_reports/1/20978b8c59df4f21b1d3907822f38ddd.pdf','approved','Synthetic local demonstration review.','2026-12-11 10:08:47.986199','2026-12-11 10:08:47.996072',1,5,904),
(2,'2026-11-23','2026-11-29','weekly_reports/1/b0bb350296594e3cb0ff5ea23e83baf4.pdf','revision_requested','Please clarify the tasks performed and the learning outcomes for this week.','2026-12-11 10:08:48.015697','2026-12-11 10:08:48.025510',1,5,914),
(3,'2026-11-30','2026-12-06','weekly_reports/1/9237817e54fd4231ac8544648aff1542.pdf','approved','','2026-12-11 10:08:48.041520','2026-12-11 14:25:14.536016',1,5,903),
(4,'2026-12-09','2026-12-15','weekly_reports/1/bc3bd1947f0e483ca9425fc05c26c34f.pdf','approved','Gay Gay Homosexual Gay','2026-12-11 14:31:31.050238','2026-12-11 14:37:28.485196',1,5,914);
ALTER TABLE `app_weeklyreport` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;

--
-- Table structure for table `auth_group`
--

DROP TABLE IF EXISTS `auth_group`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `auth_group` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `name` varchar(150) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `name` (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `auth_group`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `auth_group` WRITE;
ALTER TABLE `auth_group` DISABLE KEYS;
ALTER TABLE `auth_group` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;

--
-- Table structure for table `auth_group_permissions`
--

DROP TABLE IF EXISTS `auth_group_permissions`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `auth_group_permissions` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `group_id` int(11) NOT NULL,
  `permission_id` int(11) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `auth_group_permissions_group_id_permission_id_0cd325b0_uniq` (`group_id`,`permission_id`),
  KEY `auth_group_permissio_permission_id_84c5c92e_fk_auth_perm` (`permission_id`),
  CONSTRAINT `auth_group_permissio_permission_id_84c5c92e_fk_auth_perm` FOREIGN KEY (`permission_id`) REFERENCES `auth_permission` (`id`),
  CONSTRAINT `auth_group_permissions_group_id_b120cbf9_fk_auth_group_id` FOREIGN KEY (`group_id`) REFERENCES `auth_group` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `auth_group_permissions`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `auth_group_permissions` WRITE;
ALTER TABLE `auth_group_permissions` DISABLE KEYS;
ALTER TABLE `auth_group_permissions` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;

--
-- Table structure for table `auth_permission`
--

DROP TABLE IF EXISTS `auth_permission`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `auth_permission` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `name` varchar(255) NOT NULL,
  `content_type_id` int(11) NOT NULL,
  `codename` varchar(100) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `auth_permission_content_type_id_codename_01ab375a_uniq` (`content_type_id`,`codename`),
  CONSTRAINT `auth_permission_content_type_id_2f476e4b_fk_django_co` FOREIGN KEY (`content_type_id`) REFERENCES `django_content_type` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=81 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `auth_permission`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `auth_permission` WRITE;
ALTER TABLE `auth_permission` DISABLE KEYS;
INSERT INTO `auth_permission` VALUES
(1,'Can add log entry',1,'add_logentry'),
(2,'Can change log entry',1,'change_logentry'),
(3,'Can delete log entry',1,'delete_logentry'),
(4,'Can view log entry',1,'view_logentry'),
(5,'Can add permission',3,'add_permission'),
(6,'Can change permission',3,'change_permission'),
(7,'Can delete permission',3,'delete_permission'),
(8,'Can view permission',3,'view_permission'),
(9,'Can add group',2,'add_group'),
(10,'Can change group',2,'change_group'),
(11,'Can delete group',2,'delete_group'),
(12,'Can view group',2,'view_group'),
(13,'Can add user',4,'add_user'),
(14,'Can change user',4,'change_user'),
(15,'Can delete user',4,'delete_user'),
(16,'Can view user',4,'view_user'),
(17,'Can add content type',5,'add_contenttype'),
(18,'Can change content type',5,'change_contenttype'),
(19,'Can delete content type',5,'delete_contenttype'),
(20,'Can view content type',5,'view_contenttype'),
(21,'Can add session',6,'add_session'),
(22,'Can change session',6,'change_session'),
(23,'Can delete session',6,'delete_session'),
(24,'Can view session',6,'view_session'),
(25,'Can add organization',17,'add_organization'),
(26,'Can change organization',17,'change_organization'),
(27,'Can delete organization',17,'delete_organization'),
(28,'Can view organization',17,'view_organization'),
(29,'Can add attendance',7,'add_attendance'),
(30,'Can change attendance',7,'change_attendance'),
(31,'Can delete attendance',7,'delete_attendance'),
(32,'Can view attendance',7,'view_attendance'),
(33,'Can add attendance correction',8,'add_attendancecorrection'),
(34,'Can change attendance correction',8,'change_attendancecorrection'),
(35,'Can delete attendance correction',8,'delete_attendancecorrection'),
(36,'Can view attendance correction',8,'view_attendancecorrection'),
(37,'Can add audit log',9,'add_auditlog'),
(38,'Can change audit log',9,'change_auditlog'),
(39,'Can delete audit log',9,'delete_auditlog'),
(40,'Can view audit log',9,'view_auditlog'),
(41,'Can add evaluation criterion',12,'add_evaluationcriterion'),
(42,'Can change evaluation criterion',12,'change_evaluationcriterion'),
(43,'Can delete evaluation criterion',12,'delete_evaluationcriterion'),
(44,'Can view evaluation criterion',12,'view_evaluationcriterion'),
(45,'Can add internship placement',14,'add_internshipplacement'),
(46,'Can change internship placement',14,'change_internshipplacement'),
(47,'Can delete internship placement',14,'delete_internshipplacement'),
(48,'Can view internship placement',14,'view_internshipplacement'),
(49,'Can add evaluation',11,'add_evaluation'),
(50,'Can change evaluation',11,'change_evaluation'),
(51,'Can delete evaluation',11,'delete_evaluation'),
(52,'Can view evaluation',11,'view_evaluation'),
(53,'Can add milestone',15,'add_milestone'),
(54,'Can change milestone',15,'change_milestone'),
(55,'Can delete milestone',15,'delete_milestone'),
(56,'Can view milestone',15,'view_milestone'),
(57,'Can add milestone submission',16,'add_milestonesubmission'),
(58,'Can change milestone submission',16,'change_milestonesubmission'),
(59,'Can delete milestone submission',16,'delete_milestonesubmission'),
(60,'Can view milestone submission',16,'view_milestonesubmission'),
(61,'Can add system setting',18,'add_systemsetting'),
(62,'Can change system setting',18,'change_systemsetting'),
(63,'Can delete system setting',18,'delete_systemsetting'),
(64,'Can view system setting',18,'view_systemsetting'),
(65,'Can add user profile',19,'add_userprofile'),
(66,'Can change user profile',19,'change_userprofile'),
(67,'Can delete user profile',19,'delete_userprofile'),
(68,'Can view user profile',19,'view_userprofile'),
(69,'Can add weekly report',20,'add_weeklyreport'),
(70,'Can change weekly report',20,'change_weeklyreport'),
(71,'Can delete weekly report',20,'delete_weeklyreport'),
(72,'Can view weekly report',20,'view_weeklyreport'),
(73,'Can add evaluation score',13,'add_evaluationscore'),
(74,'Can change evaluation score',13,'change_evaluationscore'),
(75,'Can delete evaluation score',13,'delete_evaluationscore'),
(76,'Can view evaluation score',13,'view_evaluationscore'),
(77,'Can add daily log',10,'add_dailylog'),
(78,'Can change daily log',10,'change_dailylog'),
(79,'Can delete daily log',10,'delete_dailylog'),
(80,'Can view daily log',10,'view_dailylog');
ALTER TABLE `auth_permission` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;

--
-- Table structure for table `auth_user`
--

DROP TABLE IF EXISTS `auth_user`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `auth_user` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `password` varchar(128) NOT NULL,
  `last_login` datetime(6) DEFAULT NULL,
  `is_superuser` tinyint(1) NOT NULL,
  `username` varchar(150) NOT NULL,
  `first_name` varchar(150) NOT NULL,
  `last_name` varchar(150) NOT NULL,
  `email` varchar(254) NOT NULL,
  `is_staff` tinyint(1) NOT NULL,
  `is_active` tinyint(1) NOT NULL,
  `date_joined` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `username` (`username`)
) ENGINE=InnoDB AUTO_INCREMENT=7 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `auth_user`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `auth_user` WRITE;
ALTER TABLE `auth_user` DISABLE KEYS;
INSERT INTO `auth_user` VALUES
(1,'pbkdf2_sha256$1500000$0SWYDOXPTWBswdY4d06szT$VRnTBFXQ++szXCF5An3Fn+ZNOeJz6q4d2TN589OP83E=','2026-12-11 09:03:25.993993',1,'Yestin','','','flailin26@gmail.com',1,1,'2026-12-04 17:57:59.789167'),
(2,'pbkdf2_sha256$1500000$4AQbtX66aYhQ2clgVCeyMM$mamY+rcJ/MioekKXTHWtvIWdHRQCoJG84ontFC0/x0g=','2026-12-11 09:02:53.947289',0,'Yese','Local','Administrator','',0,1,'2026-12-11 09:02:25.208823'),
(3,'pbkdf2_sha256$1500000$0sEcIF9I7HKd81iEJ8MJYk$zLl54VoxO2dpv9rxy7FEqj1dthvYXy9l0xnVRTuK1rI=','2026-12-11 14:35:54.408204',0,'test_student','Demo','Student','',0,1,'2026-12-11 09:19:45.165840'),
(4,'pbkdf2_sha256$1500000$CUHq16CFbjG5qrmQjcimrX$R7h9gmTGn4NMQfIRzl6YCzINZMXkYy0Fcqk4wRO7jog=','2026-12-11 14:34:56.858297',0,'test_mentor','Demo','Mentor','',0,1,'2026-12-11 09:19:47.208631'),
(5,'pbkdf2_sha256$1500000$VMdPGtWHhYq0bR7eyO3ZTJ$nSPvnObBmSzPPJ5xOpkXJEuaSdlwmHJ7iglfzIBWDXY=','2026-12-11 14:36:19.418271',0,'test_adviser','Demo','Adviser','',0,1,'2026-12-11 09:19:49.133174'),
(6,'pbkdf2_sha256$1500000$lIp4BRvcSdAFfRHel0AgFG$bVm0/9FCgWEpdgkfieth87gyR7SbQWiB/QR7dwPZMt8=','2026-12-11 14:52:42.604486',0,'test_admin','Demo','Administrator','',0,1,'2026-12-11 09:19:51.164730');
ALTER TABLE `auth_user` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;

--
-- Table structure for table `auth_user_groups`
--

DROP TABLE IF EXISTS `auth_user_groups`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `auth_user_groups` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `user_id` int(11) NOT NULL,
  `group_id` int(11) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `auth_user_groups_user_id_group_id_94350c0c_uniq` (`user_id`,`group_id`),
  KEY `auth_user_groups_group_id_97559544_fk_auth_group_id` (`group_id`),
  CONSTRAINT `auth_user_groups_group_id_97559544_fk_auth_group_id` FOREIGN KEY (`group_id`) REFERENCES `auth_group` (`id`),
  CONSTRAINT `auth_user_groups_user_id_6a12ed8b_fk_auth_user_id` FOREIGN KEY (`user_id`) REFERENCES `auth_user` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `auth_user_groups`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `auth_user_groups` WRITE;
ALTER TABLE `auth_user_groups` DISABLE KEYS;
ALTER TABLE `auth_user_groups` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;

--
-- Table structure for table `auth_user_user_permissions`
--

DROP TABLE IF EXISTS `auth_user_user_permissions`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `auth_user_user_permissions` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `user_id` int(11) NOT NULL,
  `permission_id` int(11) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `auth_user_user_permissions_user_id_permission_id_14a6b632_uniq` (`user_id`,`permission_id`),
  KEY `auth_user_user_permi_permission_id_1fbb5f2c_fk_auth_perm` (`permission_id`),
  CONSTRAINT `auth_user_user_permi_permission_id_1fbb5f2c_fk_auth_perm` FOREIGN KEY (`permission_id`) REFERENCES `auth_permission` (`id`),
  CONSTRAINT `auth_user_user_permissions_user_id_a95ead1b_fk_auth_user_id` FOREIGN KEY (`user_id`) REFERENCES `auth_user` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `auth_user_user_permissions`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `auth_user_user_permissions` WRITE;
ALTER TABLE `auth_user_user_permissions` DISABLE KEYS;
ALTER TABLE `auth_user_user_permissions` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;

--
-- Table structure for table `django_admin_log`
--

DROP TABLE IF EXISTS `django_admin_log`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `django_admin_log` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `action_time` datetime(6) NOT NULL,
  `object_id` longtext DEFAULT NULL,
  `object_repr` varchar(200) NOT NULL,
  `action_flag` smallint(5) unsigned NOT NULL CHECK (`action_flag` >= 0),
  `change_message` longtext NOT NULL,
  `content_type_id` int(11) DEFAULT NULL,
  `user_id` int(11) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `django_admin_log_content_type_id_c4bce8eb_fk_django_co` (`content_type_id`),
  KEY `django_admin_log_user_id_c564eba6_fk_auth_user_id` (`user_id`),
  CONSTRAINT `django_admin_log_content_type_id_c4bce8eb_fk_django_co` FOREIGN KEY (`content_type_id`) REFERENCES `django_content_type` (`id`),
  CONSTRAINT `django_admin_log_user_id_c564eba6_fk_auth_user_id` FOREIGN KEY (`user_id`) REFERENCES `auth_user` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `django_admin_log`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `django_admin_log` WRITE;
ALTER TABLE `django_admin_log` DISABLE KEYS;
ALTER TABLE `django_admin_log` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;

--
-- Table structure for table `django_content_type`
--

DROP TABLE IF EXISTS `django_content_type`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `django_content_type` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `app_label` varchar(100) NOT NULL,
  `model` varchar(100) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `django_content_type_app_label_model_76bd3d3b_uniq` (`app_label`,`model`)
) ENGINE=InnoDB AUTO_INCREMENT=21 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `django_content_type`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `django_content_type` WRITE;
ALTER TABLE `django_content_type` DISABLE KEYS;
INSERT INTO `django_content_type` VALUES
(1,'admin','logentry'),
(7,'app','attendance'),
(8,'app','attendancecorrection'),
(9,'app','auditlog'),
(10,'app','dailylog'),
(11,'app','evaluation'),
(12,'app','evaluationcriterion'),
(13,'app','evaluationscore'),
(14,'app','internshipplacement'),
(15,'app','milestone'),
(16,'app','milestonesubmission'),
(17,'app','organization'),
(18,'app','systemsetting'),
(19,'app','userprofile'),
(20,'app','weeklyreport'),
(2,'auth','group'),
(3,'auth','permission'),
(4,'auth','user'),
(5,'contenttypes','contenttype'),
(6,'sessions','session');
ALTER TABLE `django_content_type` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;

--
-- Table structure for table `django_migrations`
--

DROP TABLE IF EXISTS `django_migrations`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `django_migrations` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `app` varchar(255) NOT NULL,
  `name` varchar(255) NOT NULL,
  `applied` datetime(6) NOT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=26 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `django_migrations`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `django_migrations` WRITE;
ALTER TABLE `django_migrations` DISABLE KEYS;
INSERT INTO `django_migrations` VALUES
(1,'contenttypes','0001_initial','2026-12-04 17:37:55.476454'),
(2,'auth','0001_initial','2026-12-04 17:37:56.454941'),
(3,'admin','0001_initial','2026-12-04 17:37:57.087603'),
(4,'admin','0002_logentry_remove_auto_add','2026-12-04 17:37:57.101225'),
(5,'admin','0003_logentry_add_action_flag_choices','2026-12-04 17:37:57.135094'),
(6,'contenttypes','0002_remove_content_type_name','2026-12-04 17:37:57.275530'),
(7,'auth','0002_alter_permission_name_max_length','2026-12-04 17:37:57.365846'),
(8,'auth','0003_alter_user_email_max_length','2026-12-04 17:37:57.416292'),
(9,'auth','0004_alter_user_username_opts','2026-12-04 17:37:57.430472'),
(10,'auth','0005_alter_user_last_login_null','2026-12-04 17:37:57.510441'),
(11,'auth','0006_require_contenttypes_0002','2026-12-04 17:37:57.513601'),
(12,'auth','0007_alter_validators_add_error_messages','2026-12-04 17:37:57.527451'),
(13,'auth','0008_alter_user_username_max_length','2026-12-04 17:37:57.574491'),
(14,'auth','0009_alter_user_last_name_max_length','2026-12-04 17:37:57.622810'),
(15,'auth','0010_alter_group_name_max_length','2026-12-04 17:37:57.668263'),
(16,'auth','0011_update_proxy_permissions','2026-12-04 17:37:57.679681'),
(17,'auth','0012_alter_user_first_name_max_length','2026-12-04 17:37:57.730515'),
(18,'sessions','0001_initial','2026-12-04 17:37:57.804642'),
(19,'app','0001_initial','2026-12-05 15:59:43.892532'),
(20,'app','0002_dailylog_attendance','2026-12-06 04:20:27.481203'),
(21,'app','0003_alter_dailylog_attendance','2026-12-06 04:22:45.706333'),
(22,'app','0004_alter_weeklyreport_pdf_file','2026-12-06 20:43:53.609449'),
(23,'app','0005_weeklyreport_file_size_bytes','2026-12-06 20:43:53.741602'),
(24,'app','0006_alter_milestonesubmission_options_and_more','2026-12-07 03:02:49.422666'),
(25,'app','0007_milestonesubmission_maximum_score_and_more','2026-12-07 07:18:44.549456');
ALTER TABLE `django_migrations` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;

--
-- Table structure for table `django_session`
--

DROP TABLE IF EXISTS `django_session`;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `django_session` (
  `session_key` varchar(40) NOT NULL,
  `session_data` longtext NOT NULL,
  `expire_date` datetime(6) NOT NULL,
  PRIMARY KEY (`session_key`),
  KEY `django_session_expire_date_a5c62663` (`expire_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;

--
-- Dumping data for table `django_session`
--

SET @OLD_AUTOCOMMIT=@@AUTOCOMMIT, @@AUTOCOMMIT=0;
LOCK TABLES `django_session` WRITE;
ALTER TABLE `django_session` DISABLE KEYS;
INSERT INTO `django_session` VALUES
('3vg0hv9vamuqecwv1zvo0j6o5ofx6xpk','.eJxVjMsOwiAQRf-FtSHDQDvUpXu_gQwMlaqBpI-V8d-1SRe6veec-1KBt7WEbclzmESdlVWn3y1yeuS6A7lzvTWdWl3nKepd0Qdd9LVJfl4O9--g8FK-NXRInAl7Iw68kBvTIAZTBO4sIDKB0BCdRWcNZhy9AwRPmWzsemb1_gC95TbG:1xbyHs:9lAp15g7ZdnmD6gu-DlC0bn_Ez8C27GuQtLsTTujqGE','2026-12-11 18:55:40.472435'),
('xlwenxx6ghjxrhcvxmmeh49aqyapodwm','.eJxVjDsOwjAQBe_iGln-4d1Q0ucMltdr4wBypDipEHeHSCmgfTPzXiLEba1h63kJE4uL8OL0u1FMj9x2wPfYbrNMc1uXieSuyIN2Oc6cn9fD_TuosddvDTYqLkYRATgCLhkNu2RRJ4-EqjiTy4CorSroFBDrwWsCq8GekyXx_gDn7Dd7:1xc1zG:j5XxNgqdmMLLloJxYt-4t8P9r5b2qLB9WnHAp1saQew','2026-12-11 22:52:42.619061');
ALTER TABLE `django_session` ENABLE KEYS;
UNLOCK TABLES;
COMMIT;
SET AUTOCOMMIT=@OLD_AUTOCOMMIT;
SET TIME_ZONE=@OLD_TIME_ZONE;

SET SQL_MODE=@OLD_SQL_MODE;
SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS;
SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS;
SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT;
SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS;
SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION;
/*M!100616 SET NOTE_VERBOSITY=@OLD_NOTE_VERBOSITY */;

-- Dump completed on 2026-12-11 23:38:24
